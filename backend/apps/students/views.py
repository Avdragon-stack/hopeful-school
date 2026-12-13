import csv
from pathlib import Path

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import OuterRef, Q, Subquery, Value
from django.http import FileResponse, Http404, StreamingHttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework.viewsets import ReadOnlyModelViewSet
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema

from apps.accounts.permissions import HasAccessPermission, user_role_codes
from apps.academics.models import ClassRoom
from apps.core.api import AuditedModelViewSet
from apps.core.module_control import ensure_module_available
from apps.core.services import record_audit
from .admission_services import (
    activate_student_account, add_status_event, applicant_token_matches,
    confirm_application_enrollment, issue_student_activation, new_application_credentials,
)
from .models import (
    AdmissionApplication, AdmissionConfiguration, AdmissionDocumentRequirement, AdmissionGradeOption,
    ApplicationDocument, Enrollment, Guardian, IdentityVerification, Student, StudentDocument,
    StudentGuardian, StudentIDHistory,
)
from .serializers import (
    AdmissionApplicationSerializer, AdmissionConfigurationSerializer, AdmissionDecisionSerializer,
    AdmissionDocumentRequirementSerializer, AdmissionGradeOptionSerializer, ApplicationDocumentSerializer,
    EnrollmentConfirmationSerializer, EnrollmentSerializer, GuardianSerializer, IdentityVerificationSerializer,
    PublicAdmissionConfigurationSerializer, PublicAdmissionCreateSerializer, PublicApplicationTrackSerializer,
    StudentAccountActivationSerializer, StudentDocumentSerializer, StudentIDHistorySerializer,
    StudentSerializer, validate_verified_file,
)


def _admission_configuration(require_open=False):
    configuration = AdmissionConfiguration.objects.prefetch_related(
        "grade_options__grade", "grade_options__academic_year", "document_requirements",
    ).first()
    if not configuration:
        raise ValidationError("Online admission is not configured.")
    if require_open:
        now = timezone.now()
        if not configuration.is_open:
            raise PermissionDenied("Online admission is currently closed.", code="admission_closed")
        if configuration.opens_at and configuration.opens_at > now:
            raise PermissionDenied("Online admission has not opened yet.", code="admission_not_open")
        if configuration.closes_at and configuration.closes_at <= now:
            raise PermissionDenied("Online admission is closed.", code="admission_closed")
        submitted = AdmissionApplication.objects.exclude(status=AdmissionApplication.Status.DRAFT).count()
        if configuration.application_limit and submitted >= configuration.application_limit:
            raise PermissionDenied("The online admission application limit has been reached.", code="admission_limit_reached")
    return configuration


def _public_admission_check():
    ensure_module_available(user=None, permission_code="admissions.create")


def _public_application(reference, token, *, editable=False):
    application = AdmissionApplication.objects.filter(application_number=reference).first()
    if not application or not applicant_token_matches(application, token):
        raise PermissionDenied("Application reference or tracking token is invalid.", code="invalid_application_credentials")
    if editable and application.status not in {
        AdmissionApplication.Status.DRAFT,
        AdmissionApplication.Status.MORE_INFO_REQUIRED,
        AdmissionApplication.Status.CORRECTION_REQUIRED,
    }:
        raise PermissionDenied("This application can no longer be edited.", code="application_not_editable")
    return application


class PublicAdmissionConfigurationView(APIView):
    authentication_classes = []
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "public_admission_status"

    @extend_schema(responses=PublicAdmissionConfigurationSerializer)
    def get(self, request):
        _public_admission_check()
        configuration = _admission_configuration()
        data = PublicAdmissionConfigurationSerializer(configuration).data
        now = timezone.now()
        data["accepting_applications"] = bool(
            configuration.is_open
            and (not configuration.opens_at or configuration.opens_at <= now)
            and (not configuration.closes_at or configuration.closes_at > now)
        )
        return Response(data)


class PublicAdmissionApplicationView(APIView):
    authentication_classes = []
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "public_admission"

    @extend_schema(request=PublicAdmissionCreateSerializer, responses={201: OpenApiTypes.OBJECT})
    def post(self, request):
        _public_admission_check()
        configuration = _admission_configuration(require_open=True)
        serializer = PublicAdmissionCreateSerializer(
            data=request.data, context={"configuration": configuration, "request": request},
        )
        serializer.is_valid(raise_exception=True)
        option = configuration.grade_options.get(
            academic_year=serializer.validated_data["academic_year"],
            grade=serializer.validated_data["applying_grade"], is_enabled=True,
        )
        if option.application_limit:
            count = AdmissionApplication.objects.filter(
                academic_year=option.academic_year, applying_grade=option.grade,
            ).exclude(status=AdmissionApplication.Status.DRAFT).count()
            if count >= option.application_limit:
                raise PermissionDenied("The selected grade has reached its application limit.", code="grade_application_limit")
        for _ in range(5):
            reference, token, token_hash = new_application_credentials()
            if not AdmissionApplication.all_objects.filter(application_number=reference).exists():
                break
        else:
            raise ValidationError("A secure application reference could not be generated. Try again.")
        application = serializer.save(
            application_number=reference,
            applicant_token_hash=token_hash,
            status=AdmissionApplication.Status.DRAFT,
        )
        return Response({
            "application_number": application.application_number,
            "tracking_token": token,
            "status": application.status,
            "next": "upload_documents",
        }, status=status.HTTP_201_CREATED)

    @extend_schema(request=PublicApplicationTrackSerializer, responses=OpenApiTypes.OBJECT)
    def patch(self, request):
        _public_admission_check()
        credentials = PublicApplicationTrackSerializer(data=request.data)
        credentials.is_valid(raise_exception=True)
        application = _public_application(
            credentials.validated_data["application_number"],
            credentials.validated_data["token"], editable=True,
        )
        configuration = _admission_configuration(require_open=True)
        serializer = PublicAdmissionCreateSerializer(
            application, data=request.data, partial=True,
            context={"configuration": configuration, "request": request},
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({"application_number": application.application_number, "status": application.status})


class PublicAdmissionDocumentUploadView(APIView):
    authentication_classes = []
    permission_classes = [permissions.AllowAny]
    parser_classes = [MultiPartParser, FormParser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "public_admission"

    @extend_schema(request=OpenApiTypes.OBJECT, responses={201: ApplicationDocumentSerializer})
    @transaction.atomic
    def post(self, request, reference):
        _public_admission_check()
        application = _public_application(reference, str(request.data.get("token", "")), editable=True)
        configuration = _admission_configuration(require_open=True)
        document_type = str(request.data.get("document_type", "")).strip().lower()
        file = request.FILES.get("file")
        if not document_type or not file:
            raise ValidationError({"document": "Document type and file are required."})
        requirement = configuration.document_requirements.filter(code=document_type).first()
        if not requirement:
            raise ValidationError({"document_type": "This document type is not configured for admission."})
        allowed = {f".{extension.lower().lstrip('.')}" for extension in requirement.allowed_extensions}
        validate_verified_file(file, max_size=requirement.max_size_bytes, allowed_extensions=allowed)
        current = ApplicationDocument.objects.select_for_update().filter(
            application=application, document_type=document_type, is_current=True,
        ).first()
        if current:
            current.is_current = False
            current.save(update_fields=["is_current"])
        document = ApplicationDocument.objects.create(
            application=application, requirement=requirement, document_type=document_type,
            title=requirement.title_en, file=file, original_name=Path(file.name).name,
            mime_type=getattr(file, "hga_detected_mime", "application/octet-stream"),
            file_size=file.size, replaces=current,
        )
        return Response(ApplicationDocumentSerializer(document).data, status=status.HTTP_201_CREATED)


class PublicAdmissionSubmitView(APIView):
    authentication_classes = []
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "public_admission"

    @extend_schema(request=PublicApplicationTrackSerializer, responses=OpenApiTypes.OBJECT)
    @transaction.atomic
    def post(self, request, reference):
        _public_admission_check()
        application = _public_application(reference, str(request.data.get("token", "")), editable=True)
        configuration = _admission_configuration(require_open=True)
        required_codes = set(configuration.document_requirements.filter(required=True).values_list("code", flat=True))
        uploaded_codes = set(application.documents.filter(is_current=True).values_list("document_type", flat=True))
        missing = sorted(required_codes - uploaded_codes)
        if missing:
            raise ValidationError({"documents": [f"Missing required document: {code}" for code in missing]})
        add_status_event(
            application, to_status=AdmissionApplication.Status.SUBMITTED,
            message="Application submitted for admission review.",
        )
        application.submitted_at = application.submitted_at or timezone.now()
        application.save(update_fields=["status", "submitted_at", "updated_at"])
        return Response({
            "application_number": application.application_number,
            "status": application.status,
            "message": "Application submitted successfully.",
        })


class PublicAdmissionTrackView(APIView):
    authentication_classes = []
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "public_admission_status"

    @extend_schema(request=PublicApplicationTrackSerializer, responses=OpenApiTypes.OBJECT)
    def post(self, request):
        _public_admission_check()
        serializer = PublicApplicationTrackSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        application = _public_application(
            serializer.validated_data["application_number"], serializer.validated_data["token"],
        )
        latest = application.status_events.order_by("-created_at").first()
        return Response({
            "application_number": application.application_number,
            "status": application.status,
            "status_display": application.get_status_display(),
            "message": latest.message if latest else "",
            "updated_at": application.updated_at,
        })


class PublicStudentAccountActivationView(APIView):
    authentication_classes = []
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "verification"

    @extend_schema(request=StudentAccountActivationSerializer, responses=OpenApiTypes.OBJECT)
    def post(self, request):
        serializer = StudentAccountActivationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        student = activate_student_account(**serializer.validated_data)
        return Response({
            "activated": True,
            "student_id": student.student_id,
            "next": "live_photo_and_administrator_review",
        })


def _deliver_student_activation(student, activation_token: str) -> str:
    if not activation_token or not student.email:
        return "not_applicable"
    activation_url = f"{settings.FRONTEND_URL.rstrip('/')}/student-activation?token={activation_token}"
    try:
        send_mail(
            "Activate your Hopeful Generation Academy student account",
            f"Your permanent Student ID is {student.student_id}. Set your password using this one-time link: {activation_url}",
            settings.DEFAULT_FROM_EMAIL,
            [student.email],
            fail_silently=False,
        )
        return "sent"
    except Exception:
        return "failed"


def role_codes(user):
    return user_role_codes(user)


def _csv_cell(value):
    """Neutralize spreadsheet formulas while preserving readable export values."""
    text = "" if value is None else str(value)
    if text.startswith(("=", "+", "-", "@", "\t", "\r")):
        return f"'{text}"
    return text


class _CSVBuffer:
    def write(self, value):
        return value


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
    http_method_names = ["get", "patch", "head", "options"]
    queryset = Student.objects.all().select_related("user")
    serializer_class = StudentSerializer
    permission_module = "students"
    filterset_fields = ("status", "gender", "region")
    search_fields = ("student_id", "admission_number", "first_name", "middle_name", "last_name", "guardian_links__guardian__phone")
    ordering_fields = ("student_id", "first_name", "last_name", "admission_date", "created_at")

    def get_queryset(self):
        qs = super().get_queryset()
        roles = role_codes(self.request.user)
        if self.request.user.is_superuser or roles & {"super-administrator", "admin", "school-owner", "principal", "vice-principal", "registrar", "academic-director", "counselor", "receptionist"}:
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

    @extend_schema(responses={(200, "text/csv"): OpenApiTypes.BINARY})
    @action(detail=False, methods=["get"], permission_code="students.view")
    def export(self, request):
        """Export only the students visible to the caller; never include protected identifiers."""
        active_class = Enrollment.objects.filter(
            student_id=OuterRef("pk"), status=Enrollment.Status.ACTIVE,
        ).order_by("-enrollment_date", "-created_at").values("classroom__name")[:1]
        primary_guardian = StudentGuardian.objects.filter(student_id=OuterRef("pk")).order_by(
            "-is_primary", "created_at",
        ).values("guardian__phone")[:1]
        roles = role_codes(request.user)
        may_view_contacts = request.user.is_superuser or bool(roles & {
            "super-administrator", "admin", "school-owner", "principal", "vice-principal",
            "registrar", "student", "parent-guardian",
        })
        guardian_expression = Subquery(primary_guardian) if may_view_contacts else Value("")
        rows = self.filter_queryset(self.get_queryset()).annotate(
            export_current_class=Subquery(active_class),
            export_guardian_phone=guardian_expression,
        ).values_list(
            "student_id", "first_name", "middle_name", "last_name", "gender",
            "export_current_class", "export_guardian_phone", "status", "admission_date",
        ).order_by("first_name", "middle_name", "last_name", "student_id")
        writer = csv.writer(_CSVBuffer())

        def stream_rows():
            yield "\ufeff" + writer.writerow([
                "Student ID", "Full name", "Gender", "Grade and section",
                "Guardian contact", "Status", "Admission date",
            ])
            for student_id, first, middle, last, gender, classroom, guardian, student_status, admitted in rows.iterator(chunk_size=500):
                full_name = " ".join(filter(None, (first, middle, last)))
                yield writer.writerow(map(_csv_cell, (
                    student_id, full_name, gender, classroom, guardian,
                    student_status, admitted.isoformat() if admitted else "",
                )))

        response = StreamingHttpResponse(stream_rows(), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="hga-students-{timezone.localdate():%Y-%m-%d}.csv"'
        response["Cache-Control"] = "private, no-store"
        response["X-Content-Type-Options"] = "nosniff"
        return response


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

class AdmissionConfigurationViewSet(viewsets.ModelViewSet):
    queryset = AdmissionConfiguration.objects.prefetch_related(
        "grade_options__grade", "grade_options__academic_year", "document_requirements",
    )
    serializer_class = AdmissionConfigurationSerializer
    permission_classes = [HasAccessPermission]
    permission_code = "admissions.update"
    http_method_names = ["get", "patch", "head", "options"]

    def get_object(self):
        instance, _ = AdmissionConfiguration.objects.get_or_create()
        self.check_object_permissions(self.request, instance)
        return instance

    def list(self, request, *args, **kwargs):
        return Response(self.get_serializer(self.get_object()).data)

    def partial_update(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save(updated_by=request.user)
        record_audit(request, "admission.configuration.update", instance)
        return Response(serializer.data)


class AdmissionGradeOptionViewSet(AuditedModelViewSet):
    queryset = AdmissionGradeOption.objects.select_related("configuration", "academic_year", "grade")
    serializer_class = AdmissionGradeOptionSerializer
    permission_module = "admissions"
    filterset_fields = ("academic_year", "grade", "is_enabled")

    def perform_create(self, serializer):
        configuration, _ = AdmissionConfiguration.objects.get_or_create()
        instance = serializer.save(configuration=configuration)
        record_audit(self.request, "admission.grade_option.create", instance)


class AdmissionDocumentRequirementViewSet(AuditedModelViewSet):
    queryset = AdmissionDocumentRequirement.objects.select_related("configuration")
    serializer_class = AdmissionDocumentRequirementSerializer
    permission_module = "admissions"

    def perform_create(self, serializer):
        configuration, _ = AdmissionConfiguration.objects.get_or_create()
        instance = serializer.save(configuration=configuration)
        record_audit(self.request, "admission.document_requirement.create", instance)


class AdmissionApplicationViewSet(AuditedModelViewSet):
    queryset = AdmissionApplication.objects.select_related(
        "academic_year", "applying_grade", "reviewed_by", "enrolled_student",
    ).prefetch_related("documents")
    serializer_class = AdmissionApplicationSerializer
    permission_module = "admissions"
    http_method_names = ["get", "post", "patch", "head", "options"]
    filterset_fields = ("academic_year", "applying_grade", "status", "requested_stream")
    search_fields = ("application_number", "first_name", "middle_name", "last_name", "guardian_phone")

    @transaction.atomic
    @action(detail=True, methods=["post"])
    def start_review(self, request, pk=None):
        application = AdmissionApplication.objects.select_for_update().get(pk=pk)
        if application.status != AdmissionApplication.Status.SUBMITTED:
            raise ValidationError("Only a submitted application can enter review.")
        add_status_event(application, to_status=AdmissionApplication.Status.REVIEW, actor=request.user, message="Application review started.")
        application.review_started_at = timezone.now()
        application.reviewed_by = request.user
        application.save(update_fields=["status", "review_started_at", "reviewed_by", "updated_at"])
        record_audit(request, "admission.review.start", application)
        return Response(self.get_serializer(application).data)

    def _decision_payload(self, request, *, require_reason=False):
        payload = AdmissionDecisionSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        reason = payload.validated_data.get("reason", "").strip()
        if require_reason and not reason:
            raise ValidationError({"reason": "A reason is required."})
        return reason

    @transaction.atomic
    @action(detail=True, methods=["post"])
    def request_information(self, request, pk=None):
        application = AdmissionApplication.objects.select_for_update().get(pk=pk)
        if application.status not in {AdmissionApplication.Status.SUBMITTED, AdmissionApplication.Status.REVIEW}:
            raise ValidationError("This application cannot request more information in its current state.")
        reason = self._decision_payload(request, require_reason=True)
        add_status_event(application, to_status=AdmissionApplication.Status.MORE_INFO_REQUIRED, actor=request.user, message=reason)
        application.correction_requested_at = timezone.now()
        application.reviewed_by = request.user
        application.decision_note = reason
        application.save(update_fields=["status", "correction_requested_at", "reviewed_by", "decision_note", "updated_at"])
        record_audit(request, "admission.more_information.request", application)
        return Response(self.get_serializer(application).data)

    @transaction.atomic
    @action(detail=True, methods=["post"])
    def return_for_correction(self, request, pk=None):
        application = AdmissionApplication.objects.select_for_update().get(pk=pk)
        if application.status not in {AdmissionApplication.Status.SUBMITTED, AdmissionApplication.Status.REVIEW}:
            raise ValidationError("This application cannot be returned in its current state.")
        reason = self._decision_payload(request, require_reason=True)
        add_status_event(application, to_status=AdmissionApplication.Status.CORRECTION_REQUIRED, actor=request.user, message=reason)
        application.correction_requested_at = timezone.now()
        application.reviewed_by = request.user
        application.decision_note = reason
        application.save(update_fields=["status", "correction_requested_at", "reviewed_by", "decision_note", "updated_at"])
        record_audit(request, "admission.correction.request", application)
        return Response(self.get_serializer(application).data)

    @transaction.atomic
    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        application = AdmissionApplication.objects.select_for_update().get(pk=pk)
        if application.status not in {AdmissionApplication.Status.SUBMITTED, AdmissionApplication.Status.REVIEW}:
            raise ValidationError("This application cannot be approved in its current state.")
        reason = self._decision_payload(request)
        add_status_event(application, to_status=AdmissionApplication.Status.APPROVED, actor=request.user, message=reason or "Approved for enrollment.")
        application.reviewed_by = request.user
        application.decision_note = reason
        application.decided_at = timezone.now()
        application.save(update_fields=["status", "reviewed_by", "decision_note", "decided_at", "updated_at"])
        record_audit(request, "admission.approve", application)
        return Response(self.get_serializer(application).data)

    @transaction.atomic
    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        application = AdmissionApplication.objects.select_for_update().get(pk=pk)
        if application.status in {AdmissionApplication.Status.REJECTED, AdmissionApplication.Status.ENROLLED}:
            raise ValidationError("This application cannot be rejected in its current state.")
        reason = self._decision_payload(request, require_reason=True)
        add_status_event(application, to_status=AdmissionApplication.Status.REJECTED, actor=request.user, message=reason)
        application.reviewed_by = request.user
        application.decision_note = reason
        application.decided_at = timezone.now()
        application.save(update_fields=["status", "reviewed_by", "decision_note", "decided_at", "updated_at"])
        record_audit(request, "admission.reject", application)
        return Response(self.get_serializer(application).data)

    @extend_schema(request=EnrollmentConfirmationSerializer, responses=OpenApiTypes.OBJECT)
    @action(detail=True, methods=["post"], permission_code="admissions.enroll")
    def confirm_enrollment(self, request, pk=None):
        payload = EnrollmentConfirmationSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        classroom = ClassRoom.objects.select_related("academic_year", "grade").filter(
            pk=payload.validated_data["classroom"], deleted_at__isnull=True,
        ).first()
        if not classroom:
            raise ValidationError({"classroom": "Classroom not found."})
        result = confirm_application_enrollment(
            application=self.get_object(), classroom=classroom,
            enrollment_date=payload.validated_data["enrollment_date"],
            stream=payload.validated_data["stream"], actor=request.user,
        )
        delivery = _deliver_student_activation(result.student, result.activation_token)
        record_audit(request, "admission.enrollment.confirm", result.student)
        record_audit(request, "student.id.generate", result.student)
        return Response({
            "student": StudentSerializer(result.student, context={"request": request}).data,
            "enrollment": EnrollmentSerializer(result.enrollment, context={"request": request}).data,
            "activation_delivery": delivery,
        }, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], permission_code="admissions.enroll")
    @transaction.atomic
    def resend_activation(self, request, pk=None):
        application = AdmissionApplication.objects.select_for_update().select_related(
            "enrolled_student__user",
        ).get(pk=pk)
        student = application.enrolled_student
        if application.status != AdmissionApplication.Status.ENROLLED or not student:
            raise ValidationError("Enrollment must be confirmed before issuing an activation link.")
        if not student.user_id:
            raise ValidationError("This student does not have an account to activate.")
        if student.account_status != Student.AccountStatus.PENDING_ACTIVATION:
            raise ValidationError("This account was already activated; use the password-reset workflow instead.")
        token = issue_student_activation(student, request.user)
        delivery = _deliver_student_activation(student, token)
        record_audit(request, "student.activation.reissue", student)
        return Response({"activation_delivery": delivery, "expires_in_days": 7})


class StudentIDHistoryViewSet(ReadOnlyModelViewSet):
    queryset = StudentIDHistory.objects.select_related("student", "generated_by")
    serializer_class = StudentIDHistorySerializer
    permission_classes = [HasAccessPermission]
    permission_code = "idcards.issue"
    filterset_fields = ("enrollment_year",)
    search_fields = ("generated_student_id", "student__first_name", "student__last_name")


class AdmissionDocumentContentView(APIView):
    permission_classes = [HasAccessPermission]
    permission_code = "admissions.view"

    @extend_schema(responses={(200, "application/octet-stream"): OpenApiTypes.BINARY})
    def get(self, request, pk):
        document = get_object_or_404(ApplicationDocument, pk=pk)
        try:
            handle = document.file.storage.open(document.file.name, "rb")
        except (FileNotFoundError, OSError):
            raise Http404 from None
        response = FileResponse(
            handle, content_type=document.mime_type or "application/octet-stream",
            as_attachment=True, filename=document.original_name,
        )
        response["Cache-Control"] = "private, no-store"
        response["X-Content-Type-Options"] = "nosniff"
        return response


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
