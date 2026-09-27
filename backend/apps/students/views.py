from pathlib import Path

from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied
from rest_framework.views import APIView
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema

from apps.accounts.permissions import HasAccessPermission
from apps.core.api import AuditedModelViewSet
from .models import AdmissionApplication, Enrollment, Guardian, IdentityVerification, Student, StudentDocument
from .serializers import (AdmissionApplicationSerializer, EnrollmentSerializer, GuardianSerializer,
                          IdentityVerificationSerializer, StudentDocumentSerializer, StudentSerializer)


def role_codes(user):
    return set(user.role_links.filter(is_active=True).values_list("role__code", flat=True))


def document_queryset_for(user):
    qs = StudentDocument.objects.select_related("student")
    roles = role_codes(user)
    if user.is_superuser or roles & {"super-administrator", "school-owner", "principal", "vice-principal", "registrar"}:
        return qs
    if "student" in roles:
        return qs.filter(student__user=user)
    if "parent-guardian" in roles:
        return qs.filter(student__guardian_links__guardian__user=user).distinct()
    return qs.none()


class StudentViewSet(AuditedModelViewSet):
    queryset = Student.objects.all().select_related("user")
    serializer_class = StudentSerializer
    permission_module = "students"
    filterset_fields = ("status", "gender", "region")
    search_fields = ("student_id", "admission_number", "first_name", "middle_name", "last_name", "guardian_links__guardian__phone")
    ordering_fields = ("student_id", "first_name", "last_name", "admission_date", "created_at")

    def get_queryset(self):
        qs = super().get_queryset()
        roles = role_codes(self.request.user)
        if self.request.user.is_superuser or roles & {"super-administrator", "school-owner", "principal", "vice-principal", "registrar", "academic-director", "counselor", "receptionist"}:
            return qs
        if "student" in roles:
            return qs.filter(user=self.request.user)
        if "parent-guardian" in roles:
            return qs.filter(guardian_links__guardian__user=self.request.user).distinct()
        if roles & {"teacher", "class-advisor", "department-head"}:
            return qs.filter(
                Q(enrollments__classroom__teacher_assignments__teacher__user=self.request.user) |
                Q(enrollments__classroom__advisor__user=self.request.user),
                enrollments__status="active",
            ).distinct()
        return qs.none()

class GuardianViewSet(AuditedModelViewSet):
    queryset = Guardian.objects.all()
    serializer_class = GuardianSerializer
    permission_module = "students"
    search_fields = ("first_name", "middle_name", "last_name", "phone", "email")
    def get_queryset(self):
        qs = super().get_queryset()
        roles = role_codes(self.request.user)
        if self.request.user.is_superuser or roles & {"super-administrator", "school-owner", "principal", "vice-principal", "registrar", "receptionist"}:
            return qs
        if "parent-guardian" in roles:
            return qs.filter(user=self.request.user)
        if "student" in roles:
            return qs.filter(student_links__student__user=self.request.user).distinct()
        return qs.none()

class EnrollmentViewSet(AuditedModelViewSet):
    queryset = Enrollment.objects.select_related("student", "academic_year", "classroom")
    serializer_class = EnrollmentSerializer
    permission_module = "students"
    filterset_fields = ("academic_year", "classroom", "status")
    search_fields = ("student__student_id", "student__first_name", "student__last_name", "roll_number")
    def get_queryset(self):
        qs = super().get_queryset()
        roles = role_codes(self.request.user)
        if self.request.user.is_superuser or roles & {"super-administrator", "school-owner", "principal", "vice-principal", "registrar", "academic-director"}:
            return qs
        if "student" in roles:
            return qs.filter(student__user=self.request.user)
        if "parent-guardian" in roles:
            return qs.filter(student__guardian_links__guardian__user=self.request.user).distinct()
        if roles & {"teacher", "class-advisor", "department-head"}:
            return qs.filter(Q(classroom__teacher_assignments__teacher__user=self.request.user) | Q(classroom__advisor__user=self.request.user)).distinct()
        return qs.none()

class AdmissionApplicationViewSet(AuditedModelViewSet):
    queryset = AdmissionApplication.objects.select_related("academic_year", "applying_grade")
    serializer_class = AdmissionApplicationSerializer
    permission_module = "admissions"
    filterset_fields = ("academic_year", "applying_grade", "status")
    search_fields = ("application_number", "first_name", "middle_name", "last_name", "guardian_phone")

class IdentityVerificationViewSet(AuditedModelViewSet):
    queryset = IdentityVerification.objects.select_related("student")
    serializer_class = IdentityVerificationSerializer
    permission_module = "identity"
    filterset_fields = ("status", "provider")
    search_fields = ("provider_reference", "student__student_id")
    def perform_create(self, serializer):
        serializer.validated_data["requested_by"] = self.request.user
        super().perform_create(serializer)

class StudentDocumentViewSet(AuditedModelViewSet):
    queryset = StudentDocument.objects.select_related("student")
    serializer_class = StudentDocumentSerializer
    permission_module = "documents"
    filterset_fields = ("student", "document_type", "is_confidential")

    def get_queryset(self):
        return document_queryset_for(self.request.user)

    def perform_create(self, serializer):
        student = serializer.validated_data["student"]
        roles = role_codes(self.request.user)
        privileged = self.request.user.is_superuser or bool(roles & {"super-administrator", "school-owner", "principal", "vice-principal", "registrar"})
        owns_student = student.user_id == self.request.user.id or student.guardian_links.filter(guardian__user=self.request.user).exists()
        if not privileged and not owns_student:
            raise PermissionDenied("You cannot add documents for this student.")
        file = serializer.validated_data["file"]
        serializer.validated_data.update(
            uploaded_by=self.request.user,
            file_size=file.size,
            mime_type=getattr(file, "hga_detected_mime", "application/octet-stream"),
        )
        super().perform_create(serializer)


class StudentDocumentContentView(APIView):
    permission_classes = [HasAccessPermission]
    permission_code = "documents.view"

    @extend_schema(responses={(200, "application/octet-stream"): OpenApiTypes.BINARY})
    def get(self, request, pk):
        document = get_object_or_404(document_queryset_for(request.user), pk=pk)
        if document.malware_scan_status != "clean":
            raise Http404
        try:
            handle = document.file.storage.open(document.file.name, "rb")
        except (FileNotFoundError, OSError):
            raise Http404 from None
        response = FileResponse(
            handle,
            content_type=document.mime_type or "application/octet-stream",
            as_attachment=True,
            filename=Path(document.file.name).name,
        )
        response["Cache-Control"] = "private, no-store"
        response["X-Content-Type-Options"] = "nosniff"
        return response
