from datetime import timedelta
from decimal import Decimal
from urllib.parse import quote
from django.conf import settings
from django.db.models import Avg, Count, Q, Sum
from django.db.models.functions import Coalesce, TruncDate
from django.utils import timezone
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.viewsets import ReadOnlyModelViewSet
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from apps.accounts.permissions import HasAccessPermission, user_authority_level, user_permission_codes, user_role_codes
from apps.academics.models import AcademicYear, Certificate, ClassRoom, Exam, ExamResult, StaffProfile
from apps.attendance.models import AttendanceRecord
from apps.communications.models import Announcement, SchoolEvent
from apps.finance.models import Invoice, Payment, Receipt
from apps.finance.views import scope_financial_queryset
from apps.students.models import AdmissionApplication, IdentityVerification, Student
from .api import AuditedModelViewSet
from .models import AuditLog, BackupRecord, SchoolSetting, SecurityEvent, SystemConfiguration, SystemModule
from .module_control import ensure_module_available, is_school_owner, is_system_administrator, set_module_state
from .services import record_audit
from .serializers import (
    AuditActivitySerializer, AuditLogSerializer, BackupRecordSerializer, ModuleStateSerializer,
    SchoolSettingSerializer, SecurityEventSerializer, SystemConfigurationSerializer, SystemModuleSerializer,
)

class SystemConfigurationViewSet(viewsets.ModelViewSet):
    queryset = SystemConfiguration.objects.select_related("updated_by")
    serializer_class = SystemConfigurationSerializer
    permission_classes = [HasAccessPermission]
    permission_code = "modules.manage"
    skip_module_control = True
    http_method_names = ["get", "patch", "head", "options"]

    def get_object(self):
        instance, _ = SystemConfiguration.objects.get_or_create()
        self.check_object_permissions(self.request, instance)
        return instance

    def list(self, request, *args, **kwargs):
        return Response(self.get_serializer(self.get_object()).data)

    def partial_update(self, request, *args, **kwargs):
        if not is_school_owner(request.user):
            raise PermissionDenied("Only the School Owner can change global maintenance mode.")
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        previous = instance.maintenance_mode
        serializer.save(updated_by=request.user)
        SecurityEvent.objects.create(
            event_type="global_maintenance_changed",
            severity=SecurityEvent.Severity.WARNING if instance.maintenance_mode else SecurityEvent.Severity.INFO,
            actor=request.user,
            target_type="core.systemconfiguration",
            target_id=str(instance.pk),
            details={"from": previous, "to": instance.maintenance_mode},
            ip_address=request.META.get("REMOTE_ADDR"),
            request_id=getattr(request, "request_id", ""),
        )
        record_audit(request, "system.maintenance.update", instance)
        return Response(serializer.data)


class SystemModuleViewSet(viewsets.ModelViewSet):
    queryset = SystemModule.objects.select_related("changed_by", "locked_by")
    serializer_class = SystemModuleSerializer
    permission_classes = [HasAccessPermission]
    permission_code = "modules.manage"
    skip_module_control = True
    http_method_names = ["get", "post", "patch", "head", "options"]
    filterset_fields = ("state",)
    search_fields = ("code", "name_en", "name_am")

    def perform_update(self, serializer):
        module = self.get_object()
        if not is_system_administrator(self.request.user):
            raise PermissionDenied("System module administration is required.")
        if module.state == SystemModule.State.LOCKED and not is_school_owner(self.request.user):
            raise PermissionDenied("Only the School Owner can change a locked module.")
        instance = serializer.save(changed_by=self.request.user)
        record_audit(self.request, "system.module.configure", instance)

    @action(detail=True, methods=["post"])
    def set_state(self, request, pk=None):
        payload = ModuleStateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        module = set_module_state(
            module=self.get_object(), state=payload.validated_data["state"],
            actor=request.user, request=request,
        )
        record_audit(request, "system.module.state", module)
        return Response(self.get_serializer(module).data)


class SecurityEventViewSet(ReadOnlyModelViewSet):
    queryset = SecurityEvent.objects.select_related("actor")
    serializer_class = SecurityEventSerializer
    permission_classes = [HasAccessPermission]
    permission_code = "security.view"
    skip_module_control = True
    filterset_fields = ("severity", "event_type", "actor")
    search_fields = ("target_id", "request_id")


class SchoolSettingViewSet(AuditedModelViewSet):
    queryset = SchoolSetting.objects.all()
    serializer_class = SchoolSettingSerializer
    permission_code = "settings.manage"

    def perform_create(self, serializer):
        if SchoolSetting.objects.exists():
            from rest_framework.exceptions import ValidationError
            raise ValidationError("School settings already exist; update the existing record.")
        super().perform_create(serializer)

class BackupRecordViewSet(ReadOnlyModelViewSet):
    queryset = BackupRecord.objects.select_related("initiated_by")
    serializer_class = BackupRecordSerializer
    permission_classes = [HasAccessPermission]
    permission_code = "settings.manage"
    filterset_fields = ("status", "backup_type")

class AuditLogViewSet(ReadOnlyModelViewSet):
    queryset = AuditLog.objects.select_related("actor")
    serializer_class = AuditLogSerializer
    permission_classes = [HasAccessPermission]
    permission_code = "audit.view"
    filterset_fields = ("action", "resource_type", "actor")
    search_fields = ("resource_id", "request_id", "actor__email")

class DashboardSummaryView(APIView):
    permission_classes = [HasAccessPermission]
    permission_code = "dashboard.view"

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        today = timezone.localdate()
        month_start = today.replace(day=1)
        current_year = AcademicYear.objects.filter(is_current=True).first()
        roles = user_role_codes(request.user)
        codes = user_permission_codes(request.user)
        privileged = request.user.is_superuser or "*" in codes or "reports.view" in codes
        students = Student.objects.all()
        if not privileged:
            if "parent-guardian" in roles:
                students = students.filter(guardian_links__guardian__user=request.user).distinct()
            elif "student" in roles:
                students = students.filter(user=request.user)
            elif roles & {"teacher", "class-advisor", "department-head"}:
                students = students.filter(Q(enrollments__classroom__teacher_assignments__teacher__user=request.user) | Q(enrollments__classroom__advisor__user=request.user)).distinct()
            else:
                students = students.none()
        attendance_base = AttendanceRecord.objects.filter(enrollment__student__in=students)
        attendance_today = attendance_base.filter(session__date=today)
        attendance_counts = {row["status"]: row["count"] for row in attendance_today.values("status").annotate(count=Count("id"))}
        total_mark = ExamResult.objects.filter(exam__academic_year=current_year, enrollment__student__in=students).aggregate(avg=Avg("percentage"))["avg"] if current_year else None
        finance_visible = privileged or "payments.view" in codes
        scoped_invoices = Invoice.objects.filter(student__in=students) if not privileged else Invoice.objects.all()
        scoped_payments = Payment.objects.filter(invoice__student__in=students) if not privileged else Payment.objects.all()
        outstanding = scoped_invoices.filter(status__in=["issued", "partial", "overdue"]).aggregate(total=Coalesce(Sum("balance"), Decimal("0")))["total"] if finance_visible else Decimal("0")
        today_payments = scoped_payments.filter(status="successful", confirmed_at__date=today).aggregate(total=Coalesce(Sum("amount"), Decimal("0")))["total"] if finance_visible else Decimal("0")
        monthly_revenue = scoped_payments.filter(status="successful", confirmed_at__date__gte=month_start).aggregate(total=Coalesce(Sum("amount"), Decimal("0")))["total"] if finance_visible else Decimal("0")
        enrollment = list(students.filter(status="active", enrollments__academic_year=current_year, enrollments__status="active").values("enrollments__classroom__grade__name").annotate(count=Count("id")).order_by("enrollments__classroom__grade__order")) if current_year else []
        gender = list(students.filter(status="active").values("gender").annotate(count=Count("id")))
        trend_start = today - timedelta(days=6)
        attendance_trend = list(attendance_base.filter(session__date__gte=trend_start).values("session__date", "status").annotate(count=Count("id")).order_by("session__date"))
        revenue_trend = list(scoped_payments.filter(status="successful", confirmed_at__date__gte=today - timedelta(days=180)).annotate(month=TruncDate("confirmed_at")).values("month").annotate(total=Sum("amount")).order_by("month")) if finance_visible else []
        upcoming_exams = Exam.objects.filter(exam_date__gte=today)
        event_audiences = ["all"]
        announcement_filter = Q(audience="all")
        if not privileged:
            upcoming_exams = upcoming_exams.filter(classroom__enrollments__student__in=students).distinct()
            if "parent-guardian" in roles:
                event_audiences.append("parents")
                announcement_filter |= Q(audience="parents") | Q(audience="class", classroom__enrollments__student__in=students)
            elif "student" in roles:
                event_audiences.append("students")
                announcement_filter |= Q(audience="students") | Q(audience="class", classroom__enrollments__student__in=students)
            else:
                event_audiences.extend(["staff", "teachers"])
                announcement_filter |= Q(audience__in=["staff", "teachers"]) | Q(audience="class", classroom__enrollments__student__in=students)
        events = SchoolEvent.objects.filter(starts_at__date__gte=today)
        announcements = Announcement.objects.filter(published_at__isnull=False)
        if not privileged:
            events = events.filter(audience__in=event_audiences)
            announcements = announcements.filter(announcement_filter).distinct()
        return Response({
            "academic_year": current_year.name if current_year else None,
            "metrics": {
                "total_students": students.count(), "active_students": students.filter(status="active").count(),
                "new_admissions": AdmissionApplication.objects.filter(created_at__date__gte=month_start).count() if privileged else 0,
                "teachers": StaffProfile.objects.filter(is_teacher=True, is_active=True).count() if privileged else 0,
                "classes": (ClassRoom.objects.filter(academic_year=current_year).count() if privileged else ClassRoom.objects.filter(academic_year=current_year, enrollments__student__in=students).distinct().count()) if current_year else 0,
                "present_today": attendance_counts.get("present", 0), "absent_today": attendance_counts.get("absent", 0),
                "late_today": attendance_counts.get("late", 0), "outstanding_tuition": outstanding,
                "today_payments": today_payments, "monthly_revenue": monthly_revenue,
                "average_score": round(total_mark, 1) if total_mark is not None else None,
            },
            "charts": {"enrollment_by_grade": enrollment, "gender_distribution": gender, "attendance_trend": attendance_trend, "revenue_trend": revenue_trend},
            "upcoming_exams": list(upcoming_exams.order_by("exam_date").values("id", "title", "exam_date", "classroom__name", "subject__name")[:5]),
            "upcoming_events": list(events.order_by("starts_at").values("id", "title", "event_type", "starts_at", "location")[:5]),
            "announcements": list(announcements.order_by("-published_at").values("id", "title", "published_at", "audience")[:4]),
            "recent_activity": AuditActivitySerializer(
                AuditLog.objects.select_related("actor")[:7], many=True
            ).data if request.user.is_superuser or "*" in codes or "audit.view" in codes else [],
            "alerts": {
                "overdue_invoices": scoped_invoices.filter(status="overdue").count() if finance_visible else 0,
                "pending_applications": AdmissionApplication.objects.filter(status__in=["submitted", "review", "verification"]).count() if privileged else 0,
                "pending_identity_reviews": IdentityVerification.objects.filter(status="manual_review").count() if privileged else 0,
            },
        })

class GlobalSearchView(APIView):
    permission_classes = [HasAccessPermission]
    permission_code = "search.use"
    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        q = request.query_params.get("q", "").strip()[:100]
        if len(q) < 2:
            return Response({"results": []})
        results = []
        roles = user_role_codes(request.user)
        codes = user_permission_codes(request.user)

        def permission_available(permission_code):
            if "*" not in codes and permission_code not in codes:
                return False
            if (
                settings.REQUIRE_PRIVILEGED_MFA and user_authority_level(request.user) <= 3 and
                not request.user.two_factor_enabled
            ):
                return False
            try:
                ensure_module_available(user=request.user, permission_code=permission_code)
            except APIException:
                return False
            return True

        if permission_available("students.view"):
            students = Student.objects.all()
            privileged_students = request.user.is_superuser or bool(
                roles & {
                    "super-administrator", "admin", "school-owner", "principal", "vice-principal", "registrar",
                    "academic-director", "counselor", "receptionist",
                }
            )
            if not privileged_students:
                if "parent-guardian" in roles:
                    students = students.filter(guardian_links__guardian__user=request.user)
                elif "student" in roles:
                    students = students.filter(user=request.user)
                elif roles & {"teacher", "class-advisor", "department-head"}:
                    students = students.filter(
                        Q(enrollments__classroom__teacher_assignments__teacher__user=request.user) |
                        Q(enrollments__classroom__advisor__user=request.user),
                        enrollments__status="active",
                    )
                else:
                    students = students.none()
            students = students.filter(
                Q(student_id__icontains=q) | Q(first_name__icontains=q) |
                Q(middle_name__icontains=q) | Q(last_name__icontains=q) |
                Q(guardian_links__guardian__phone__icontains=q),
            ).distinct()[:8]
            for student in students:
                results.append({
                    "type": "student", "id": str(student.id), "title": student.full_name,
                    "subtitle": student.student_id,
                    "url": f"/students?search={quote(student.student_id, safe='')}",
                })

        if permission_available("payments.view"):
            invoices = scope_financial_queryset(
                Invoice.objects.select_related("student"), request.user,
            ).filter(
                Q(invoice_number__icontains=q) | Q(student__student_id__icontains=q) |
                Q(student__first_name__icontains=q) | Q(student__last_name__icontains=q),
            ).distinct()[:5]
            for invoice in invoices:
                results.append({
                    "type": "invoice", "id": str(invoice.id), "title": invoice.invoice_number,
                    "subtitle": f"ETB {invoice.balance} outstanding",
                    "url": f"/finance?invoice={invoice.id}",
                })
            receipts = scope_financial_queryset(
                Receipt.objects.select_related("student"), request.user,
            ).filter(
                Q(receipt_number__icontains=q) | Q(student__student_id__icontains=q),
            ).distinct()[:5]
            for receipt in receipts:
                results.append({
                    "type": "receipt", "id": str(receipt.id), "title": receipt.receipt_number,
                    "subtitle": f"ETB {receipt.amount}",
                    "url": f"/finance?receipt={receipt.id}",
                })
        return Response({"results": results[:15]})

class HealthView(APIView):
    authentication_classes = []
    permission_classes = [permissions.AllowAny]
    @extend_schema(responses={200: OpenApiTypes.OBJECT, 503: OpenApiTypes.OBJECT})
    def get(self, request):
        from django.db import connection
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
            return Response({"status": "ok", "database": "ok"})
        except Exception:
            return Response({"status": "degraded", "database": "unavailable"}, status=status.HTTP_503_SERVICE_UNAVAILABLE)

class PublicCertificateVerificationView(APIView):
    authentication_classes = []
    permission_classes = [permissions.AllowAny]
    @extend_schema(responses={200: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT})
    def get(self, request, certificate_id):
        certificate = Certificate.objects.select_related("enrollment__student").filter(certificate_id=certificate_id, revoked_at__isnull=True).first()
        if not certificate:
            return Response({"valid": False, "message": "Certificate not found or no longer valid."}, status=status.HTTP_404_NOT_FOUND)
        student = certificate.enrollment.student
        return Response({"valid": True, "certificate_id": certificate.certificate_id, "student": f"{student.first_name} {student.last_name[:1]}.", "certificate": certificate.certificate_type, "issued": certificate.issued_on.year})
