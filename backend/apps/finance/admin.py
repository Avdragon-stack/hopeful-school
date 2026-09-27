from django.contrib import admin

from .models import (
    Discount, FeeStructure, FeeType, Invoice, InvoiceItem, Payment, PaymentProviderAttempt,
    PaymentWebhookEvent, Receipt, Refund, Scholarship,
)


@admin.register(PaymentWebhookEvent)
class PaymentWebhookEventAdmin(admin.ModelAdmin):
    list_display = ("provider", "event_id", "payment", "signature_valid", "outcome", "received_at")
    list_filter = ("provider", "signature_valid", "outcome")
    search_fields = ("event_id", "provider_reference", "payment__payment_number")
    exclude = ("payload_encrypted",)
    readonly_fields = [field.name for field in PaymentWebhookEvent._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(PaymentProviderAttempt)
class PaymentProviderAttemptAdmin(admin.ModelAdmin):
    list_display = ("payment", "provider", "status", "provider_reference", "created_at")
    list_filter = ("provider", "status")
    readonly_fields = ("request_fingerprint", "response_summary")


admin.site.register([Discount, FeeStructure, FeeType, Invoice, InvoiceItem, Payment, Receipt, Refund, Scholarship])
