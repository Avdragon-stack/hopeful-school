from pathlib import Path
from zipfile import BadZipFile, ZipFile

from rest_framework import serializers
from apps.accounts.permissions import user_role_codes
from apps.core.encryption import encrypt_value
from .models import (
    AdmissionApplication, AdmissionConfiguration, AdmissionDocumentRequirement, AdmissionGradeOption,
    ApplicationDocument, Enrollment, Guardian, IdentityVerification, Student, StudentDocument,
    StudentGuardian, StudentIDHistory,
)


def validate_verified_file(value, *, max_size=10 * 1024 * 1024, allowed_extensions=None):
    if value.size > max_size:
        raise serializers.ValidationError(f"File size must not exceed {max_size // (1024 * 1024)} MB.")
    extension = Path(value.name).suffix.lower()
    allowed = set(allowed_extensions or {".pdf", ".jpg", ".jpeg", ".png", ".docx"})
    if extension not in allowed:
        raise serializers.ValidationError("This file extension is not allowed.")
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
        read_only_fields = (
            "id", "created_at", "updated_at", "user", "student_id", "enrollment_year", "account_status",
        )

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

class AdmissionDocumentRequirementSerializer(serializers.ModelSerializer):
    class Meta:
        model = AdmissionDocumentRequirement
        fields = (
            "id", "code", "title_en", "title_am", "required", "allowed_extensions",
            "max_size_bytes", "order",
        )
        read_only_fields = ("id",)

    def validate_allowed_extensions(self, value):
        allowed = {"pdf", "jpg", "jpeg", "png", "docx"}
        normalized = [str(item).lower().lstrip(".") for item in value]
        if not normalized or set(normalized) - allowed:
            raise serializers.ValidationError("Use one or more supported document extensions.")
        return normalized


class AdmissionGradeOptionSerializer(serializers.ModelSerializer):
    grade_name = serializers.CharField(source="grade.name", read_only=True)
    academic_year_name = serializers.CharField(source="academic_year.name", read_only=True)

    class Meta:
        model = AdmissionGradeOption
        fields = "__all__"
        read_only_fields = ("id", "configuration", "created_at", "updated_at")

    def validate(self, attrs):
        instance = self.instance or AdmissionGradeOption(configuration=AdmissionConfiguration.objects.first())
        for key, value in attrs.items():
            setattr(instance, key, value)
        instance.clean()
        return attrs


class AdmissionConfigurationSerializer(serializers.ModelSerializer):
    grade_options = AdmissionGradeOptionSerializer(many=True, read_only=True)
    document_requirements = AdmissionDocumentRequirementSerializer(many=True, read_only=True)

    class Meta:
        model = AdmissionConfiguration
        fields = (
            "id", "is_open", "opens_at", "closes_at", "application_limit",
            "instructions_en", "instructions_am", "required_fields", "grade_options",
            "document_requirements", "updated_by", "created_at", "updated_at",
        )
        read_only_fields = ("id", "updated_by", "created_at", "updated_at")

    def validate_required_fields(self, value):
        supported = {
            "contact_number", "email", "residential_address", "guardian_address",
            "previous_school", "previous_grade",
        }
        normalized = list(dict.fromkeys(str(item) for item in value))
        if set(normalized) - supported:
            raise serializers.ValidationError("One or more configured fields are unsupported.")
        return normalized

    def validate(self, attrs):
        instance = self.instance or AdmissionConfiguration()
        for key, value in attrs.items():
            setattr(instance, key, value)
        instance.clean()
        return attrs


class PublicAdmissionConfigurationSerializer(AdmissionConfigurationSerializer):
    class Meta(AdmissionConfigurationSerializer.Meta):
        fields = (
            "is_open", "opens_at", "closes_at", "application_limit", "instructions_en",
            "instructions_am", "required_fields", "grade_options", "document_requirements",
        )


class PublicAdmissionCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = AdmissionApplication
        fields = (
            "academic_year", "applying_grade", "first_name", "middle_name", "last_name",
            "gender", "date_of_birth", "contact_number", "email", "residential_address",
            "guardian_name", "guardian_relationship", "guardian_phone", "guardian_address",
            "previous_school", "previous_grade", "requested_stream",
        )

    def validate(self, attrs):
        configuration = self.context["configuration"]
        academic_year = attrs.get("academic_year", getattr(self.instance, "academic_year", None))
        applying_grade = attrs.get("applying_grade", getattr(self.instance, "applying_grade", None))
        requested_stream = attrs.get("requested_stream", getattr(self.instance, "requested_stream", ""))
        option = configuration.grade_options.filter(
            academic_year=academic_year, grade=applying_grade, is_enabled=True,
        ).first()
        if not option:
            raise serializers.ValidationError({"applying_grade": "This grade is not open for online admission."})
        if requested_stream not in option.available_streams:
            raise serializers.ValidationError({"requested_stream": "This stream is not available for the selected grade."})
        missing = {
            field: "This field is required by the current admission configuration."
            for field in configuration.required_fields
            if not str(attrs.get(field, getattr(self.instance, field, ""))).strip()
        }
        if missing:
            raise serializers.ValidationError(missing)
        return attrs


class ApplicationDocumentSerializer(serializers.ModelSerializer):
    content_url = serializers.SerializerMethodField()

    class Meta:
        model = ApplicationDocument
        fields = (
            "id", "requirement", "document_type", "title", "original_name", "mime_type",
            "file_size", "malware_scan_status", "uploaded_at", "is_current", "replaces", "content_url",
        )
        read_only_fields = fields

    def get_content_url(self, obj) -> str:
        return f"/api/backend/admission-documents/{obj.pk}/content/"


class AdmissionApplicationSerializer(serializers.ModelSerializer):
    applying_grade_name = serializers.CharField(source="applying_grade.name", read_only=True)
    academic_year_name = serializers.CharField(source="academic_year.name", read_only=True)
    documents = ApplicationDocumentSerializer(many=True, read_only=True)

    class Meta:
        model = AdmissionApplication
        exclude = ("deleted_at", "applicant_token_hash")
        read_only_fields = tuple(
            field.name for field in AdmissionApplication._meta.fields
            if field.name not in {"admission_test_score", "interview_at", "interview_note", "decision_note"}
        ) + ("applying_grade_name", "academic_year_name", "documents")


class AdmissionDecisionSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=1000, required=False, allow_blank=True)


class EnrollmentConfirmationSerializer(serializers.Serializer):
    classroom = serializers.UUIDField()
    enrollment_date = serializers.DateField()
    stream = serializers.ChoiceField(choices=AdmissionGradeOption.Stream.choices)


class PublicApplicationTrackSerializer(serializers.Serializer):
    application_number = serializers.CharField(max_length=40)
    token = serializers.CharField(min_length=30, max_length=200, write_only=True)


class StudentAccountActivationSerializer(serializers.Serializer):
    token = serializers.CharField(min_length=30, max_length=200, write_only=True)
    password = serializers.CharField(min_length=10, max_length=128, write_only=True, trim_whitespace=False)


class StudentIDHistorySerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source="student.full_name", read_only=True)

    class Meta:
        model = StudentIDHistory
        fields = "__all__"
        read_only_fields = tuple(field.name for field in StudentIDHistory._meta.fields)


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
        return validate_verified_file(value)
