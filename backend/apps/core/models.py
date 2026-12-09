import uuid
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class ActiveManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(deleted_at__isnull=True)


class TimeStampedModel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class SoftDeleteModel(TimeStampedModel):
    deleted_at = models.DateTimeField(null=True, blank=True, db_index=True)
    objects = ActiveManager()
    all_objects = models.Manager()

    class Meta:
        abstract = True


class SchoolSetting(TimeStampedModel):
    name = models.CharField(max_length=200, default="Hopeful Generation Academy")
    motto = models.CharField(max_length=250, blank=True)
    logo = models.ImageField(upload_to="school/", blank=True, null=True)
    primary_color = models.CharField(max_length=7, default="#163F35")
    accent_color = models.CharField(max_length=7, default="#F3A83B")
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    address = models.TextField(blank=True)
    currency = models.CharField(max_length=3, default="ETB")
    default_language = models.CharField(max_length=5, choices=[("en", "English"), ("am", "Amharic")], default="en")
    calendar_system = models.CharField(max_length=12, choices=[("gregorian", "Gregorian"), ("ethiopian", "Ethiopian")], default="gregorian")
    timezone = models.CharField(max_length=64, default="Africa/Addis_Ababa")

    def clean(self):
        if SchoolSetting.objects.exclude(pk=self.pk).exists():
            raise ValidationError("Only one school settings record is allowed.")

    def __str__(self):
        return self.name


class AuditLog(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="audit_events")
    action = models.CharField(max_length=80, db_index=True)
    resource_type = models.CharField(max_length=120, db_index=True)
    resource_id = models.CharField(max_length=64, blank=True, db_index=True)
    before = models.JSONField(default=dict, blank=True)
    after = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=500, blank=True)
    request_id = models.CharField(max_length=64, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["resource_type", "resource_id", "created_at"])]

    def save(self, *args, **kwargs):
        if self.pk and AuditLog.objects.filter(pk=self.pk).exists():
            raise ValidationError("Audit events are immutable.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Audit events are immutable.")


class BackupRecord(TimeStampedModel):
    class Status(models.TextChoices):
        STARTED = "started", "Started"
        SUCCESSFUL = "successful", "Successful"
        FAILED = "failed", "Failed"

    backup_type = models.CharField(max_length=20, choices=[("automatic", "Automatic"), ("manual", "Manual")])
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.STARTED, db_index=True)
    storage_location = models.CharField(max_length=300, blank=True)
    size_bytes = models.PositiveBigIntegerField(null=True, blank=True)
    checksum_sha256 = models.CharField(max_length=64, blank=True)
    started_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    initiated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="initiated_backups")
    failure_reason = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["-started_at"]


class SystemConfiguration(TimeStampedModel):
    maintenance_mode = models.BooleanField(default=False)
    maintenance_message_en = models.CharField(max_length=300, default="The school platform is temporarily under maintenance.")
    maintenance_message_am = models.CharField(max_length=300, default="የትምህርት ቤቱ ስርዓት ለጊዜው በጥገና ላይ ነው።")
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="system_configuration_updates",
    )

    def clean(self):
        if SystemConfiguration.objects.exclude(pk=self.pk).exists():
            raise ValidationError("Only one system configuration record is allowed.")


class SystemModule(TimeStampedModel):
    class State(models.TextChoices):
        ACTIVE = "active", "Active"
        INACTIVE = "inactive", "Inactive"
        LOCKED = "locked", "Locked by School Owner"
        MAINTENANCE = "maintenance", "Maintenance"

    code = models.SlugField(max_length=60, unique=True)
    name_en = models.CharField(max_length=120)
    name_am = models.CharField(max_length=120)
    description = models.CharField(max_length=300, blank=True)
    state = models.CharField(max_length=15, choices=State.choices, default=State.ACTIVE, db_index=True)
    state_before_lock = models.CharField(
        max_length=15,
        choices=[(State.ACTIVE, "Active"), (State.INACTIVE, "Inactive"), (State.MAINTENANCE, "Maintenance")],
        default=State.ACTIVE,
    )
    maintenance_message_en = models.CharField(max_length=300, blank=True)
    maintenance_message_am = models.CharField(max_length=300, blank=True)
    configuration = models.JSONField(default=dict, blank=True)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="module_state_changes",
    )
    locked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="locked_system_modules",
    )
    locked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["name_en"]


class SecurityEvent(models.Model):
    class Severity(models.TextChoices):
        INFO = "info", "Information"
        WARNING = "warning", "Warning"
        CRITICAL = "critical", "Critical"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event_type = models.CharField(max_length=80, db_index=True)
    severity = models.CharField(max_length=12, choices=Severity.choices, default=Severity.INFO, db_index=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="security_events",
    )
    target_type = models.CharField(max_length=100, blank=True)
    target_id = models.CharField(max_length=64, blank=True)
    details = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    request_id = models.CharField(max_length=64, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["severity", "event_type", "created_at"])]

    def save(self, *args, **kwargs):
        if self.pk and SecurityEvent.objects.filter(pk=self.pk).exists():
            raise ValidationError("Security events are immutable.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Security events are immutable.")


class IntegrationEvent(TimeStampedModel):
    class Kind(models.TextChoices):
        PAYMENT = "payment", "Payment"
        IDENTITY = "identity", "Identity"
        SMS = "sms", "SMS"
        EMAIL = "email", "Email"
        AI = "ai", "AI"

    kind = models.CharField(max_length=20, choices=Kind.choices)
    provider = models.CharField(max_length=80)
    external_reference = models.CharField(max_length=200, blank=True)
    idempotency_key = models.CharField(max_length=120, unique=True)
    status = models.CharField(max_length=30, default="pending", db_index=True)
    request_payload = models.JSONField(default=dict, blank=True)
    response_payload = models.JSONField(default=dict, blank=True)
    error_code = models.CharField(max_length=80, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["kind", "provider", "status"])]
