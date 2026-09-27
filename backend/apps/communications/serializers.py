from rest_framework import serializers
from .models import Announcement, Notification, SchoolEvent

class AnnouncementSerializer(serializers.ModelSerializer):
    author_name = serializers.CharField(source="author.get_full_name", read_only=True)
    class Meta:
        model = Announcement
        exclude = ("deleted_at",)
        read_only_fields = ("author",)

class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = "__all__"
        read_only_fields = ("recipient", "status", "sent_at", "provider_reference", "failure_reason")

class SchoolEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = SchoolEvent
        exclude = ("deleted_at",)
        read_only_fields = ("created_by",)
