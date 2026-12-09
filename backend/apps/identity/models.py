import hashlib
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from apps.core.models import TimeStampedModel


class ImmutableEvidenceModel(TimeStampedModel):
    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if self.pk and self.__class__.objects.filter(pk=self.pk).exists():
            raise ValidationError("Security evidence records are immutable.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Security evidence records are immutable.")


class ConsentDocument(TimeStampedModel):
    class Purpose(models.TextChoices):
        PROTECTED_PHOTO = "protected_photo", "Protected account photo"

    version = models.CharField(max_length=30)
    language = models.CharField(max_length=5, choices=[("en", "English"), ("am", "Amharic")])
    purpose = models.CharField(max_length=40, choices=Purpose.choices, default=Purpose.PROTECTED_PHOTO)
    title = models.CharField(max_length=200)
    body = models.TextField()
    text_hash = models.CharField(max_length=64, editable=False)
    effective_from = models.DateTimeField(default=timezone.now)
    effective_until = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["version", "language", "purpose"], name="unique_consent_document_version")]

    def save(self, *args, **kwargs):
        self.text_hash = hashlib.sha256(self.body.strip().encode()).hexdigest()
        super().save(*args, **kwargs)


class GuardianConsent(ImmutableEvidenceModel):
    class Decision(models.TextChoices):
        GRANTED = "granted", "Granted"
        REVOKED = "revoked", "Revoked"

    subject = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="photo_consent_events")
    guardian = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="guardian_consent_events")
    document = models.ForeignKey(ConsentDocument, on_delete=models.PROTECT, related_name="consent_events")
    decision = models.CharField(max_length=12, choices=Decision.choices)
    document_text_hash = models.CharField(max_length=64)
    signed_at = models.DateTimeField(default=timezone.now)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=500, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="recorded_guardian_consents")
    reason = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["-signed_at", "-created_at"]
        indexes = [models.Index(fields=["subject", "document", "signed_at"])]


class CaptureSession(TimeStampedModel):
    class Status(models.TextChoices):
        ISSUED = "issued", "Issued"
        SUBMITTED = "submitted", "Submitted"
        EXPIRED = "expired", "Expired"
        CANCELLED = "cancelled", "Cancelled"
        FAILED = "failed", "Failed"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="photo_capture_sessions")
    token_hash = models.CharField(max_length=64, unique=True)
    challenge = models.JSONField(default=list)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.ISSUED, db_index=True)
    issued_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField(db_index=True)
    consumed_at = models.DateTimeField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "status", "expires_at"])]

    @staticmethod
    def digest(raw: str) -> str:
        return hashlib.sha256(raw.encode()).hexdigest()

    @classmethod
    def expiry(cls):
        return timezone.now() + timedelta(minutes=10)


class LivenessCheck(ImmutableEvidenceModel):
    class Result(models.TextChoices):
        PASSED = "passed", "Passed"
        FAILED = "failed", "Failed"
        INCONCLUSIVE = "inconclusive", "Inconclusive"

    capture_session = models.OneToOneField(CaptureSession, on_delete=models.PROTECT, related_name="liveness_check")
    provider = models.CharField(max_length=80)
    provider_reference = models.CharField(max_length=160, unique=True)
    result = models.CharField(max_length=20, choices=Result.choices, db_index=True)
    score = models.DecimalField(max_digits=6, decimal_places=5, null=True, blank=True)
    production_grade = models.BooleanField(default=False)
    challenge_evidence = models.JSONField(default=dict, blank=True)
    raw_response_encrypted = models.TextField(blank=True)
    checked_at = models.DateTimeField(default=timezone.now)
    failure_code = models.CharField(max_length=80, blank=True)


class ProtectedPhoto(TimeStampedModel):
    class Status(models.TextChoices):
        PENDING_REVIEW = "pending_review", "Pending administrator review"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        RETAKE_REQUIRED = "retake_required", "Retake required"
        REVOKED = "revoked", "Revoked"
        EXPIRED = "expired", "Expired"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="protected_photos")
    capture_session = models.OneToOneField(CaptureSession, on_delete=models.PROTECT, related_name="protected_photo")
    encrypted_blob = models.BinaryField()
    mime_type = models.CharField(max_length=50)
    byte_size = models.PositiveIntegerField()
    checksum_sha256 = models.CharField(max_length=64, db_index=True)
    width = models.PositiveIntegerField()
    height = models.PositiveIntegerField()
    captured_at = models.DateTimeField(default=timezone.now)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING_REVIEW, db_index=True)
    quality_results = models.JSONField(default=dict)
    replaces = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="replacement_photos")
    approved_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True, db_index=True)
    retention_until = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-captured_at"]
        constraints = [models.UniqueConstraint(fields=["user"], condition=models.Q(status="approved"), name="one_approved_photo_per_user")]
        indexes = [models.Index(fields=["user", "status", "captured_at"])]


class PhotoReview(ImmutableEvidenceModel):
    class Decision(models.TextChoices):
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        RETAKE = "retake", "Retake required"

    photo = models.ForeignKey(ProtectedPhoto, on_delete=models.PROTECT, related_name="reviews")
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="photo_reviews")
    decision = models.CharField(max_length=12, choices=Decision.choices)
    reason = models.CharField(max_length=1000, blank=True)
    reviewed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-reviewed_at"]


class DigitalID(TimeStampedModel):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        REVOKED = "revoked", "Revoked"
        EXPIRED = "expired", "Expired"
        REPLACED = "replaced", "Replaced"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="digital_ids")
    photo = models.ForeignKey(ProtectedPhoto, on_delete=models.PROTECT, related_name="digital_ids")
    card_number = models.CharField(max_length=40, unique=True)
    token_hash = models.CharField(max_length=64, unique=True)
    token_encrypted = models.TextField()
    issued_at = models.DateTimeField(default=timezone.now)
    valid_from = models.DateField(default=timezone.localdate)
    valid_until = models.DateField(db_index=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ACTIVE, db_index=True)
    issued_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="issued_digital_ids")
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="revoked_digital_ids")
    revoke_reason = models.CharField(max_length=500, blank=True)
    replacement_of = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="replacement_cards",
    )
    replacement_reason = models.CharField(max_length=500, blank=True)
    print_count = models.PositiveIntegerField(default=0)
    last_printed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-issued_at"]
        constraints = [models.UniqueConstraint(fields=["user"], condition=models.Q(status="active"), name="one_active_digital_id_per_user")]


class IDCardHistory(ImmutableEvidenceModel):
    class Action(models.TextChoices):
        ISSUED = "issued", "Issued"
        PRINTED = "printed", "Printed"
        REPLACED = "replaced", "Replaced"
        REVOKED = "revoked", "Revoked"

    card = models.ForeignKey(DigitalID, on_delete=models.PROTECT, related_name="history_events")
    action = models.CharField(max_length=15, choices=Action.choices)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL,
        related_name="id_card_history_events",
    )
    reason = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["-created_at"]


class PhotoAccessEvent(ImmutableEvidenceModel):
    photo = models.ForeignKey(ProtectedPhoto, on_delete=models.PROTECT, related_name="access_events")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="photo_access_events")
    purpose = models.CharField(max_length=80)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=500, blank=True)


class IDScanEvent(ImmutableEvidenceModel):
    card = models.ForeignKey(DigitalID, null=True, blank=True, on_delete=models.PROTECT, related_name="scan_events")
    scanner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="id_scan_events")
    outcome = models.CharField(max_length=30, db_index=True)
    reason = models.CharField(max_length=160, blank=True)
    gate = models.CharField(max_length=100, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=500, blank=True)
