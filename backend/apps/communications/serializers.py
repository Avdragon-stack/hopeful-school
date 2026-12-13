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
        fields = (
            "id", "notification_type", "title", "message", "channel", "status",
            "action_url", "created_at", "updated_at", "sent_at", "read_at",
        )
        read_only_fields = fields

class SchoolEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = SchoolEvent
        exclude = ("deleted_at",)
        read_only_fields = ("created_by",)
