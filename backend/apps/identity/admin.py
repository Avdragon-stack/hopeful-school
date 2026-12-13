from django.contrib import admin

from .models import (
    CaptureSession, ConsentDocument, DigitalID, GuardianConsent, IDScanEvent,
    LivenessCheck, PhotoAccessEvent, PhotoReview, ProtectedPhoto,
)


@admin.register(ConsentDocument)
class ConsentDocumentAdmin(admin.ModelAdmin):
    list_display = ("version", "language", "purpose", "is_active", "effective_from")
    list_filter = ("language", "purpose", "is_active")


@admin.register(GuardianConsent)
class GuardianConsentAdmin(admin.ModelAdmin):
    list_display = ("subject", "guardian", "decision", "document", "signed_at")
    list_filter = ("decision", "document__version")
    readonly_fields = [field.name for field in GuardianConsent._meta.fields]


@admin.register(CaptureSession)
class CaptureSessionAdmin(admin.ModelAdmin):
    list_display = ("user", "status", "issued_at", "expires_at", "consumed_at")
    list_filter = ("status",)
    readonly_fields = ("token_hash", "challenge", "ip_address", "user_agent")


@admin.register(LivenessCheck)
class LivenessCheckAdmin(admin.ModelAdmin):
    list_display = ("capture_session", "provider", "result", "production_grade", "checked_at")
    list_filter = ("provider", "result", "production_grade")
    readonly_fields = [field.name for field in LivenessCheck._meta.fields]


@admin.register(ProtectedPhoto)
class ProtectedPhotoAdmin(admin.ModelAdmin):
    list_display = ("user", "status", "captured_at", "approved_at", "expires_at")
    list_filter = ("status",)
    exclude = ("encrypted_blob",)


@admin.register(PhotoReview)
class PhotoReviewAdmin(admin.ModelAdmin):
    list_display = ("photo", "reviewer", "decision", "reviewed_at")
    list_filter = ("decision",)
    readonly_fields = [field.name for field in PhotoReview._meta.fields]


@admin.register(DigitalID)
class DigitalIDAdmin(admin.ModelAdmin):
    list_display = ("card_number", "user", "status", "valid_from", "valid_until")
    list_filter = ("status",)
    exclude = ("token_hash", "token_encrypted")


admin.site.register(PhotoAccessEvent)
admin.site.register(IDScanEvent)
