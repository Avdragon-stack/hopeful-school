from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from PIL import Image, UnidentifiedImageError
from rest_framework import serializers
from .models import AuditLog, BackupRecord, SchoolSetting, SecurityEvent, SystemConfiguration, SystemModule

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

class SystemConfigurationSerializer(serializers.ModelSerializer):
    class Meta:
        model = SystemConfiguration
        fields = (
            "id", "maintenance_mode", "maintenance_message_en", "maintenance_message_am",
            "updated_by", "created_at", "updated_at",
        )
        read_only_fields = ("id", "updated_by", "created_at", "updated_at")


class SystemModuleSerializer(serializers.ModelSerializer):
    changed_by_name = serializers.CharField(source="changed_by.get_full_name", read_only=True)
    locked_by_name = serializers.CharField(source="locked_by.get_full_name", read_only=True)

    class Meta:
        model = SystemModule
        fields = (
            "id", "code", "name_en", "name_am", "description", "state", "state_before_lock",
            "maintenance_message_en", "maintenance_message_am", "configuration",
            "changed_by", "changed_by_name", "locked_by", "locked_by_name", "locked_at",
            "created_at", "updated_at",
        )
        read_only_fields = (
            "id", "code", "name_en", "name_am", "state", "state_before_lock", "changed_by",
            "changed_by_name", "locked_by", "locked_by_name", "locked_at", "created_at", "updated_at",
        )

    def validate_configuration(self, value):
        if len(str(value)) > 10_000:
            raise serializers.ValidationError("Module configuration is too large.")
        return value


class ModuleStateSerializer(serializers.Serializer):
    state = serializers.ChoiceField(choices=SystemModule.State.choices)


class SecurityEventSerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.get_full_name", read_only=True)

    class Meta:
        model = SecurityEvent
        fields = (
            "id", "event_type", "severity", "actor", "actor_name", "target_type", "target_id",
            "details", "ip_address", "request_id", "created_at",
        )
        read_only_fields = fields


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
