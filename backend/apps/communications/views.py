from django.db.models import Q
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from apps.accounts.permissions import HasAccessPermission, user_role_codes
from apps.core.api import AuditedModelViewSet
from apps.core.services import record_audit
from .models import Announcement, Notification, SchoolEvent
from .serializers import AnnouncementSerializer, NotificationSerializer, SchoolEventSerializer

class AnnouncementViewSet(AuditedModelViewSet):
    queryset = Announcement.objects.select_related("author", "classroom")
    serializer_class = AnnouncementSerializer
    permission_module = "announcements"
    filterset_fields = ("audience", "classroom", "is_pinned")
    search_fields = ("title", "body")
    def get_queryset(self):
        qs = super().get_queryset()
        roles = user_role_codes(self.request.user)
        if self.request.user.is_superuser or roles & {"super-administrator", "school-owner", "principal", "vice-principal", "academic-director", "registrar", "receptionist"}:
            return qs
        if "parent-guardian" in roles:
            return qs.filter(Q(audience="all") | Q(audience="parents") | Q(audience="class", classroom__enrollments__student__guardian_links__guardian__user=self.request.user)).distinct()
        if "student" in roles:
            return qs.filter(Q(audience="all") | Q(audience="students") | Q(audience="class", classroom__enrollments__student__user=self.request.user)).distinct()
        return qs.filter(Q(audience="all") | Q(audience__in=["staff", "teachers"]) | Q(audience="class", classroom__teacher_assignments__teacher__user=self.request.user)).distinct()
    def perform_create(self, serializer):
        instance = serializer.save(author=self.request.user)
        record_audit(self.request, "announcement.create", instance)

class NotificationViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Notification.objects.none()
    serializer_class = NotificationSerializer
    permission_classes = [HasAccessPermission]
    permission_code = "notifications.view"
    def get_queryset(self):
        return Notification.objects.filter(recipient=self.request.user)
    @action(detail=True, methods=["post"])
    def mark_read(self, request, pk=None):
        notification = self.get_object()
        notification.status = Notification.Status.READ
        notification.read_at = timezone.now()
        notification.save(update_fields=["status", "read_at", "updated_at"])
        return Response(self.get_serializer(notification).data)

class SchoolEventViewSet(AuditedModelViewSet):
    queryset = SchoolEvent.objects.all()
    serializer_class = SchoolEventSerializer
    permission_module = "events"
    filterset_fields = ("event_type", "audience")
    search_fields = ("title", "description", "location")
    def get_queryset(self):
        qs = super().get_queryset()
        roles = user_role_codes(self.request.user)
        if self.request.user.is_superuser or roles & {"super-administrator", "school-owner", "principal", "vice-principal", "academic-director", "registrar", "receptionist"}:
            return qs
        if "parent-guardian" in roles:
            return qs.filter(audience__in=["all", "parents"])
        if "student" in roles:
            return qs.filter(audience__in=["all", "students"])
        return qs.filter(audience__in=["all", "staff", "teachers"])
    def perform_create(self, serializer):
        instance = serializer.save(created_by=self.request.user)
        record_audit(self.request, "event.create", instance)
