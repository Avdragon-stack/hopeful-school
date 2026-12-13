from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from apps.accounts.permissions import user_role_codes
from apps.core.api import AuditedModelViewSet
from apps.core.services import record_audit
from .models import BookCopy, BookLoan, CounselingSession, DisciplineRecord, InventoryItem, LibraryBook, StaffLeave, TransportRoute, Vehicle
from .serializers import (BookLoanSerializer, CounselingSessionSerializer, DisciplineRecordSerializer, InventoryItemSerializer,
                          LibraryBookSerializer, StaffLeaveSerializer, TransportRouteSerializer, VehicleSerializer)

class LibraryBookViewSet(AuditedModelViewSet):
    serializer_class = LibraryBookSerializer
    permission_module = "library"
    search_fields = ("title", "isbn", "authors__name")
    def get_queryset(self): return LibraryBook.objects.prefetch_related("authors").annotate(available_copies=Count("copies", filter=Q(copies__status="available")))

class BookLoanViewSet(AuditedModelViewSet):
    queryset = BookLoan.objects.select_related("copy__book", "student", "staff__user")
    serializer_class = BookLoanSerializer
    permission_module = "library"
    filterset_fields = ("student", "staff", "returned_at")
    http_method_names = ["get", "post", "head", "options"]

    @transaction.atomic
    def perform_create(self, serializer):
        copy = BookCopy.objects.select_for_update().get(pk=serializer.validated_data["copy"].pk)
        if copy.status != BookCopy.Status.AVAILABLE:
            raise ValidationError({"copy": "This book copy is not available."})
        if serializer.validated_data["due_at"] <= timezone.now():
            raise ValidationError({"due_at": "The due date must be in the future."})
        instance = serializer.save(copy=copy, borrowed_at=timezone.now(), issued_by=self.request.user)
        copy.status = BookCopy.Status.ON_LOAN
        copy.save(update_fields=["status", "updated_at"])
        record_audit(self.request, "library.loan.issue", instance)

    @action(detail=True, methods=["post"], permission_code="library.update")
    @transaction.atomic
    def return_book(self, request, pk=None):
        loan = self.get_queryset().select_for_update().get(pk=pk)
        if loan.returned_at:
            raise ValidationError("This loan is already closed.")
        copy = BookCopy.objects.select_for_update().get(pk=loan.copy_id)
        loan.returned_at = timezone.now()
        loan.save(update_fields=["returned_at", "updated_at"])
        copy.status = BookCopy.Status.AVAILABLE
        copy.save(update_fields=["status", "updated_at"])
        record_audit(request, "library.loan.return", loan)
        return Response(self.get_serializer(loan).data)

class VehicleViewSet(AuditedModelViewSet):
    queryset = Vehicle.objects.all()
    serializer_class = VehicleSerializer
    permission_module = "transport"

class TransportRouteViewSet(AuditedModelViewSet):
    queryset = TransportRoute.objects.select_related("vehicle").prefetch_related("stops")
    serializer_class = TransportRouteSerializer
    permission_module = "transport"

class InventoryItemViewSet(AuditedModelViewSet):
    queryset = InventoryItem.objects.select_related("category", "assigned_to")
    serializer_class = InventoryItemSerializer
    permission_module = "inventory"
    search_fields = ("asset_code", "name", "location")
    filterset_fields = ("category", "condition", "location")

class DisciplineRecordViewSet(AuditedModelViewSet):
    queryset = DisciplineRecord.objects.select_related("student", "responsible_staff", "created_by")
    serializer_class = DisciplineRecordSerializer
    permission_code = "discipline.manage"
    filterset_fields = ("student", "category", "incident_date")
    def perform_create(self, serializer):
        instance = serializer.save(created_by=self.request.user)
        record_audit(self.request, "discipline.create", instance)

class CounselingSessionViewSet(AuditedModelViewSet):
    queryset = CounselingSession.objects.select_related("student", "counselor__user", "created_by")
    serializer_class = CounselingSessionSerializer
    permission_code = "counseling.manage"
    filterset_fields = ("student", "counselor", "status")

    def get_queryset(self):
        qs = super().get_queryset()
        roles = user_role_codes(self.request.user)
        if "counselor" in roles and not self.request.user.is_superuser and not roles & {"super-administrator", "school-owner", "principal"}:
            return qs.filter(counselor__user=self.request.user)
        return qs

    def perform_create(self, serializer):
        roles = user_role_codes(self.request.user)
        if "counselor" in roles and not self.request.user.is_superuser and not roles & {"super-administrator", "school-owner", "principal"}:
            profile = getattr(self.request.user, "staff_profile", None)
            if not profile:
                raise PermissionDenied("A counselor staff profile is required.")
            serializer.validated_data["counselor"] = profile
        instance = serializer.save(created_by=self.request.user)
        record_audit(self.request, "counseling.create", instance)

class StaffLeaveViewSet(AuditedModelViewSet):
    queryset = StaffLeave.objects.select_related("staff", "approved_by")
    serializer_class = StaffLeaveSerializer
    permission_module = "staff"
    filterset_fields = ("staff", "status", "leave_type")
