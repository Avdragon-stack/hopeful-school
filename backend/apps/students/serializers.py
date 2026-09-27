from pathlib import Path
from zipfile import BadZipFile, ZipFile

from rest_framework import serializers
from apps.accounts.permissions import user_role_codes
from apps.core.encryption import encrypt_value
from .models import AdmissionApplication, Enrollment, Guardian, IdentityVerification, Student, StudentDocument, StudentGuardian

class GuardianSerializer(serializers.ModelSerializer):
    class Meta:
        model = Guardian
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at", "deleted_at", "user")

class StudentSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)
    masked_fayda = serializers.CharField(read_only=True)
    current_class = serializers.SerializerMethodField()
    guardian_phone = serializers.SerializerMethodField()
    fayda_id = serializers.CharField(write_only=True, required=False, allow_blank=True, min_length=8)

    class Meta:
        model = Student
        # Protected identity photos are available only through expiring,
        # authenticated identity grants and are never exposed as media URLs.
        exclude = ("fayda_encrypted", "fayda_last_four", "passport_number_encrypted", "photo", "deleted_at")
        read_only_fields = ("id", "created_at", "updated_at", "user")

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return fields
        roles = user_role_codes(request.user)
        full_record_roles = {"super-administrator", "admin", "school-owner", "principal", "vice-principal", "registrar", "student", "parent-guardian"}
        if request.user.is_superuser or roles & full_record_roles:
            return fields
        for field in (
            "user", "masked_fayda", "birth_certificate_number", "father_name", "grandfather_name",
            "date_of_birth", "place_of_birth", "nationality", "region", "zone", "woreda", "kebele",
            "city", "sub_city", "house_number", "current_address", "phone", "email",
            "emergency_contact_name", "emergency_contact_phone", "previous_school", "guardian_phone",
        ):
            fields.pop(field, None)
        return fields

    def get_current_class(self, obj) -> str:
        enrollment = obj.enrollments.filter(status="active").select_related("classroom").first()
        return enrollment.classroom.name if enrollment else ""

    def get_guardian_phone(self, obj) -> str:
        link = obj.guardian_links.select_related("guardian").order_by("-is_primary").first()
        return link.guardian.phone if link else ""

    def _apply_fayda(self, validated_data):
        value = validated_data.pop("fayda_id", "")
        if value:
            validated_data["fayda_encrypted"] = encrypt_value(value)
            validated_data["fayda_last_four"] = value[-4:]
        return validated_data

    def create(self, validated_data):
        return super().create(self._apply_fayda(validated_data))

    def update(self, instance, validated_data):
        return super().update(instance, self._apply_fayda(validated_data))

class StudentGuardianSerializer(serializers.ModelSerializer):
    class Meta:
        model = StudentGuardian
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class EnrollmentSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source="student.full_name", read_only=True)
    classroom_name = serializers.CharField(source="classroom.name", read_only=True)
    class Meta:
        model = Enrollment
        exclude = ("deleted_at",)
        read_only_fields = ("id", "created_at", "updated_at", "decided_by", "decision_at")

class AdmissionApplicationSerializer(serializers.ModelSerializer):
    applying_grade_name = serializers.CharField(source="applying_grade.name", read_only=True)

    class Meta:
        model = AdmissionApplication
        exclude = ("deleted_at",)
        read_only_fields = ("id", "created_at", "updated_at", "submitted_at", "decided_at", "enrolled_student")

class IdentityVerificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = IdentityVerification
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at", "verified_at", "requested_by", "reviewed_by")

class StudentDocumentSerializer(serializers.ModelSerializer):
    content_url = serializers.SerializerMethodField()

    class Meta:
        model = StudentDocument
        exclude = ("deleted_at",)
        read_only_fields = ("id", "created_at", "updated_at", "uploaded_by", "file_size", "mime_type", "malware_scan_status", "content_url")
        extra_kwargs = {"file": {"write_only": True}}

    def get_content_url(self, obj) -> str | None:
        if obj.malware_scan_status != "clean":
            return None
        return f"/api/backend/student-documents/{obj.pk}/content/"

    def validate_document_type(self, value):
        if value == StudentDocument.Type.PHOTO:
            raise serializers.ValidationError("Account and ID photos must be captured live through the protected identity workflow.")
        return value

    def validate_file(self, value):
        if value.size > 10 * 1024 * 1024:
            raise serializers.ValidationError("File size must not exceed 10 MB.")
        extension = Path(value.name).suffix.lower()
        value.seek(0)
        head = value.read(16)
        detected = ""
        if extension == ".pdf" and head.startswith(b"%PDF-"):
            detected = "application/pdf"
        elif extension in {".jpg", ".jpeg"} and head.startswith(b"\xff\xd8\xff"):
            detected = "image/jpeg"
        elif extension == ".png" and head.startswith(b"\x89PNG\r\n\x1a\n"):
            detected = "image/png"
        elif extension == ".docx" and head.startswith(b"PK\x03\x04"):
            value.seek(0)
            try:
                with ZipFile(value) as archive:
                    names = set(archive.namelist())
                if {"[Content_Types].xml", "word/document.xml"}.issubset(names):
                    detected = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            except (BadZipFile, OSError):
                detected = ""
        value.seek(0)
        if not detected:
            raise serializers.ValidationError("Only verified PDF, JPEG, PNG, or DOCX documents are accepted.")
        value.hga_detected_mime = detected
        return value
