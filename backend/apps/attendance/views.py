from django.db import transaction
from rest_framework import status, viewsets
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from apps.accounts.permissions import HasAccessPermission, user_role_codes
from apps.core.api import AuditedModelViewSet
from apps.core.services import record_audit
from .models import AttendanceRecord, AttendanceSession, StaffAttendance
from .serializers import (AttendanceBulkSerializer, AttendanceRecordSerializer, AttendanceScanSerializer,
                          AttendanceSessionSerializer, StaffAttendanceSerializer)
from .services import record_scan

ATTENDANCE_ADMIN_ROLES = {"super-administrator", "school-owner", "principal", "vice-principal", "academic-director"}
def attendance_class_ids(user):
    from apps.academics.models import ClassRoom
    roles = user_role_codes(user)
    if user.is_superuser or roles & ATTENDANCE_ADMIN_ROLES:
        return None
    return ClassRoom.objects.filter(models.Q(teacher_assignments__teacher__user=user) | models.Q(advisor__user=user)).values_list("id", flat=True)

from django.db import models

class AttendanceSessionViewSet(AuditedModelViewSet):
    queryset = AttendanceSession.objects.select_related("classroom", "taken_by").prefetch_related("records__enrollment__student")
    serializer_class = AttendanceSessionSerializer
    permission_code = "attendance.manage"
    filterset_fields = ("classroom", "date")
    def get_queryset(self):
        qs = super().get_queryset()
        ids = attendance_class_ids(self.request.user)
        return qs if ids is None else qs.filter(classroom_id__in=ids)
    def perform_create(self, serializer):
        ids = attendance_class_ids(self.request.user)
        if ids is not None and serializer.validated_data["classroom"].id not in set(ids):
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("You may take attendance only for an assigned class.")
        instance = serializer.save(taken_by=self.request.user)
        record_audit(self.request, "attendance.session.create", instance)

class AttendanceRecordViewSet(AuditedModelViewSet):
    queryset = AttendanceRecord.objects.select_related("session", "enrollment__student")
    serializer_class = AttendanceRecordSerializer
    permission_code = "attendance.manage"
    filterset_fields = ("session", "enrollment", "status")
    def get_queryset(self):
        qs = super().get_queryset()
        ids = attendance_class_ids(self.request.user)
        return qs if ids is None else qs.filter(session__classroom_id__in=ids)
    def _validate_scope(self, serializer):
        session = serializer.validated_data.get("session", getattr(serializer.instance, "session", None))
        enrollment = serializer.validated_data.get("enrollment", getattr(serializer.instance, "enrollment", None))
        ids = attendance_class_ids(self.request.user)
        if session and ids is not None and not ids.filter(pk=session.classroom_id).exists():
            raise PermissionDenied("You may record attendance only for an assigned class.")
        if session and enrollment and (
            enrollment.classroom_id != session.classroom_id or enrollment.status != "active"
        ):
            raise ValidationError({"enrollment": "An active enrollment in the attendance class is required."})

    def perform_create(self, serializer):
        self._validate_scope(serializer)
        instance = serializer.save(recorded_by=self.request.user, source=AttendanceRecord.Source.MANUAL)
        record_audit(self.request, "attendance.record", instance)

    def perform_update(self, serializer):
        self._validate_scope(serializer)
        super().perform_update(serializer)

    @action(detail=False, methods=["post"])
    def bulk(self, request):
        payload = AttendanceBulkSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        session = payload.validated_data["session"]
        ids = attendance_class_ids(request.user)
        if ids is not None and session.classroom_id not in set(ids):
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("You may take attendance only for an assigned class.")
        saved = []
        with transaction.atomic():
            for item in payload.validated_data["records"]:
                serializer = AttendanceRecordSerializer(data={"session": session.id, **item})
                serializer.is_valid(raise_exception=True)
                enrollment = serializer.validated_data["enrollment"]
                if enrollment.classroom_id != session.classroom_id or enrollment.status != "active":
                    raise ValidationError({"records": "Every record must use an active enrollment in the attendance class."})
                obj, _ = AttendanceRecord.objects.update_or_create(session=session, enrollment=enrollment, defaults={"status": serializer.validated_data["status"], "source": "manual", "recorded_by": request.user, "note": serializer.validated_data.get("note", "")})
                saved.append(obj)
        return Response(AttendanceRecordSerializer(saved, many=True).data)

class AttendanceScanView(APIView):
    permission_classes = [HasAccessPermission]
    permission_code = "attendance.manage"
    @extend_schema(request=AttendanceScanSerializer, responses={200: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT})
    def post(self, request):
        serializer = AttendanceScanSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        session = AttendanceSession.objects.get(pk=data["session_id"])
        ids = attendance_class_ids(request.user)
        if ids is not None and session.classroom_id not in set(ids):
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("You may scan attendance only for an assigned class.")
        scan = record_scan(token=data["token"], session=session, idempotency_key=data["idempotency_key"], user=request.user, device_id=data.get("device_id", ""))
        return Response({"accepted": scan.accepted, "reason": scan.rejection_reason, "attendance_record_id": scan.attendance_record_id}, status=status.HTTP_200_OK if scan.accepted else status.HTTP_409_CONFLICT)

class StaffAttendanceViewSet(AuditedModelViewSet):
    queryset = StaffAttendance.objects.select_related("staff__user")
    serializer_class = StaffAttendanceSerializer
    permission_module = "staff"
    filterset_fields = ("staff", "date", "status")

    def perform_create(self, serializer):
        instance = serializer.save(recorded_by=self.request.user)
        record_audit(self.request, "staff.attendance.record", instance)
