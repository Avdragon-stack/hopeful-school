from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from PIL import Image, UnidentifiedImageError
from rest_framework import serializers
from .models import AuditLog, BackupRecord, SchoolSetting

class SchoolSettingSerializer(serializers.ModelSerializer):
    primary_color = serializers.RegexField(r"^#[0-9A-Fa-f]{6}$")
    accent_color = serializers.RegexField(r"^#[0-9A-Fa-f]{6}$")

    class Meta:
        model = SchoolSetting
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

    def validate_currency(self, value):
        value = value.upper()
        if len(value) != 3 or not value.isalpha():
            raise serializers.ValidationError("Use a three-letter ISO currency code.")
        return value

    def validate_timezone(self, value):
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise serializers.ValidationError("Use a valid IANA timezone.") from exc
        return value

    def validate_logo(self, value):
        if not value:
            return value
        if value.size > 2 * 1024 * 1024:
            raise serializers.ValidationError("Logo size must not exceed 2 MB.")
        try:
            value.seek(0)
            with Image.open(value) as image:
                image.verify()
                if image.format not in {"PNG", "JPEG", "WEBP"}:
                    raise serializers.ValidationError("Logo must be a verified PNG, JPEG, or WebP image.")
                if image.width > 4096 or image.height > 4096:
                    raise serializers.ValidationError("Logo dimensions must not exceed 4096 × 4096 pixels.")
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
            raise serializers.ValidationError("Logo must be a valid image.") from exc
        finally:
            value.seek(0)
        return value

class BackupRecordSerializer(serializers.ModelSerializer):
    initiated_by_name = serializers.CharField(source="initiated_by.get_full_name", read_only=True)
    class Meta:
        model = BackupRecord
        fields = "__all__"
        read_only_fields = tuple(f.name for f in BackupRecord._meta.fields)

class AuditActivitySerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.get_full_name", read_only=True)

    class Meta:
        model = AuditLog
        fields = ("id", "actor_name", "action", "resource_type", "created_at")
        read_only_fields = fields


class AuditLogSerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.get_full_name", read_only=True)
    class Meta:
        model = AuditLog
        fields = "__all__"
        read_only_fields = tuple(f.name for f in AuditLog._meta.fields)
