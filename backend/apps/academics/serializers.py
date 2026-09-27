from pathlib import Path
from zipfile import BadZipFile, ZipFile

from rest_framework import serializers
from apps.accounts.permissions import user_role_codes
from .models import (AcademicYear, Assignment, AssignmentSubmission, ClassRoom, Department, Exam, ExamResult,
                     GradeLevel, GradingBand, GradingScale, Section, StaffProfile, Subject, SubjectOffering,
                     TeacherAssignment, TimetableSlot)


def validate_academic_upload(value):
    if value.size > 10 * 1024 * 1024:
        raise serializers.ValidationError("File size must not exceed 10 MB.")
    extension = Path(value.name).suffix.lower()
    value.seek(0)
    head = value.read(16)
    valid = (
        extension == ".pdf" and head.startswith(b"%PDF-") or
        extension in {".jpg", ".jpeg"} and head.startswith(b"\xff\xd8\xff") or
        extension == ".png" and head.startswith(b"\x89PNG\r\n\x1a\n")
    )
    if extension == ".docx" and head.startswith(b"PK\x03\x04"):
        value.seek(0)
        try:
            with ZipFile(value) as archive:
                names = set(archive.namelist())
            valid = {"[Content_Types].xml", "word/document.xml"}.issubset(names)
        except (BadZipFile, OSError):
            valid = False
    value.seek(0)
    if not valid:
        raise serializers.ValidationError("Only verified PDF, JPEG, PNG, or DOCX files are accepted.")
    return value


class AcademicYearSerializer(serializers.ModelSerializer):
    class Meta:
        model = AcademicYear
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at", "closed_at")

class GradeLevelSerializer(serializers.ModelSerializer):
    class Meta:
        model = GradeLevel
        fields = "__all__"

class SectionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Section
        fields = "__all__"

class ClassRoomSerializer(serializers.ModelSerializer):
    grade_name = serializers.CharField(source="grade.name", read_only=True)
    section_name = serializers.CharField(source="section.name", read_only=True)
    enrolled_count = serializers.IntegerField(read_only=True)
    class Meta:
        model = ClassRoom
        exclude = ("deleted_at",)
        read_only_fields = ("id", "created_at", "updated_at")

class SubjectSerializer(serializers.ModelSerializer):
    class Meta:
        model = Subject
        exclude = ("deleted_at",)
        read_only_fields = ("id", "created_at", "updated_at")

class StaffProfileSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(source="user.get_full_name", read_only=True)
    email = serializers.EmailField(source="user.email", read_only=True)
    class Meta:
        model = StaffProfile
        # Staff identity photos are delivered only by the protected identity
        # workflow, never as generic media URLs.
        exclude = ("photo", "deleted_at")
        read_only_fields = ("id", "created_at", "updated_at", "user")

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return fields
        roles = user_role_codes(request.user)
        personnel_roles = {"super-administrator", "admin", "school-owner", "principal", "vice-principal", "human-resources"}
        if not request.user.is_superuser and not roles & personnel_roles:
            for field in ("user", "gender", "date_of_birth", "address", "employment_date", "contract_type"):
                fields.pop(field, None)
        return fields

class DepartmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Department
        exclude = ("deleted_at",)

class SubjectOfferingSerializer(serializers.ModelSerializer):
    class Meta:
        model = SubjectOffering
        fields = "__all__"

class TeacherAssignmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = TeacherAssignment
        fields = "__all__"

class TimetableSlotSerializer(serializers.ModelSerializer):
    subject_name = serializers.CharField(source="teacher_assignment.offering.subject.name", read_only=True)
    teacher_name = serializers.CharField(source="teacher_assignment.teacher.user.get_full_name", read_only=True)
    class Meta:
        model = TimetableSlot
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")
    def validate(self, attrs):
        instance = self.instance or TimetableSlot()
        for key, value in attrs.items(): setattr(instance, key, value)
        instance.clean()
        return attrs

class GradingBandSerializer(serializers.ModelSerializer):
    class Meta:
        model = GradingBand
        fields = "__all__"

class GradingScaleSerializer(serializers.ModelSerializer):
    bands = GradingBandSerializer(many=True, read_only=True)
    class Meta:
        model = GradingScale
        fields = "__all__"

class ExamSerializer(serializers.ModelSerializer):
    subject_name = serializers.CharField(source="subject.name", read_only=True)
    class Meta:
        model = Exam
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class ExamResultSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source="enrollment.student.full_name", read_only=True)
    class Meta:
        model = ExamResult
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at", "percentage", "letter_grade", "is_passing", "entered_by", "approved_by", "approved_at")
    def validate(self, attrs):
        instance = self.instance or ExamResult()
        for key, value in attrs.items(): setattr(instance, key, value)
        instance.clean()
        return attrs

class AssignmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Assignment
        exclude = ("deleted_at",)
        read_only_fields = ("id", "created_at", "updated_at")
        extra_kwargs = {"attachment": {"write_only": True}}

    def validate_attachment(self, value):
        return validate_academic_upload(value)


class AssignmentSubmissionSerializer(serializers.ModelSerializer):
    class Meta:
        model = AssignmentSubmission
        fields = "__all__"
        read_only_fields = (
            "id", "created_at", "updated_at", "submitted_at", "mark", "feedback",
            "graded_by", "graded_at",
        )
        extra_kwargs = {"file": {"write_only": True}}

    def validate_file(self, value):
        return validate_academic_upload(value)


class AssignmentGradeSerializer(serializers.Serializer):
    mark = serializers.DecimalField(max_digits=6, decimal_places=2, min_value=0)
    feedback = serializers.CharField(max_length=4000, required=False, allow_blank=True)

    def validate_mark(self, value):
        maximum = self.context["submission"].assignment.maximum_mark
        if value > maximum:
            raise serializers.ValidationError(f"Mark cannot exceed {maximum}.")
        return value
