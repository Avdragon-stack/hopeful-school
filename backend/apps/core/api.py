from django.db import transaction
from django.utils import timezone
from rest_framework import viewsets
from apps.accounts.permissions import HasAccessPermission
from .services import record_audit, serializable_snapshot


class AuditedModelViewSet(viewsets.ModelViewSet):
    permission_classes = [HasAccessPermission]
    permission_code = None
    permission_module = None

    @transaction.atomic
    def perform_create(self, serializer):
        instance = serializer.save()
        record_audit(self.request, "create", instance)

    @transaction.atomic
    def perform_update(self, serializer):
        before = serializable_snapshot(self.get_object())
        instance = serializer.save()
        record_audit(self.request, "update", instance, before)

    @transaction.atomic
    def perform_destroy(self, instance):
        before = serializable_snapshot(instance)
        resource_id = str(instance.pk)
        if hasattr(instance, "deleted_at"):
            instance.deleted_at = timezone.now()
            instance.save(update_fields=["deleted_at", "updated_at"])
        else:
            instance.delete()
        record_audit(self.request, "delete", instance, before, resource_id=resource_id)
