from decimal import Decimal
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from apps.core.models import SoftDeleteModel, TimeStampedModel


class FeeType(SoftDeleteModel):
    code = models.CharField(max_length=30, unique=True)
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    is_recurring = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    def __str__(self): return self.name


class FeeStructure(TimeStampedModel):
    academic_year = models.ForeignKey("academics.AcademicYear", on_delete=models.PROTECT, related_name="fee_structures")
    grade = models.ForeignKey("academics.GradeLevel", on_delete=models.PROTECT, related_name="fee_structures")
    fee_type = models.ForeignKey(FeeType, on_delete=models.PROTECT, related_name="structures")
    amount = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0"))])
    due_day = models.PositiveSmallIntegerField(null=True, blank=True)
    is_mandatory = models.BooleanField(default=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["academic_year", "grade", "fee_type"], name="unique_fee_structure")]


class Discount(TimeStampedModel):
    class Kind(models.TextChoices):
        PERCENT = "percent", "Percentage"
        FIXED = "fixed", "Fixed amount"
    name = models.CharField(max_length=120)
    kind = models.CharField(max_length=10, choices=Kind.choices)
    value = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0"))])
    valid_from = models.DateField()
    valid_until = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True)


class Scholarship(TimeStampedModel):
    student = models.ForeignKey("students.Student", on_delete=models.PROTECT, related_name="scholarships")
    academic_year = models.ForeignKey("academics.AcademicYear", on_delete=models.PROTECT, related_name="scholarships")
    name = models.CharField(max_length=150)
    amount = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0"))])
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="approved_scholarships")
    note = models.TextField(blank=True)


class Invoice(SoftDeleteModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        ISSUED = "issued", "Issued"
        PARTIAL = "partial", "Partially paid"
        PAID = "paid", "Paid"
        OVERDUE = "overdue", "Overdue"
        VOID = "void", "Void"

    invoice_number = models.CharField(max_length=40, unique=True)
    student = models.ForeignKey("students.Student", on_delete=models.PROTECT, related_name="invoices")
    academic_year = models.ForeignKey("academics.AcademicYear", on_delete=models.PROTECT, related_name="invoices")
    issue_date = models.DateField()
    due_date = models.DateField(db_index=True)
    subtotal = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    discount_total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    penalty_total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    paid_total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    balance = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    currency = models.CharField(max_length=3, default="ETB")
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.DRAFT, db_index=True)
    note = models.TextField(blank=True)
    class Meta:
        ordering = ["-issue_date", "-created_at"]
        indexes = [models.Index(fields=["student", "status"]), models.Index(fields=["academic_year", "status"])]


class InvoiceItem(TimeStampedModel):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="items")
    fee_type = models.ForeignKey(FeeType, on_delete=models.PROTECT, related_name="invoice_items")
    description = models.CharField(max_length=200)
    quantity = models.DecimalField(max_digits=8, decimal_places=2, default=1)
    unit_amount = models.DecimalField(max_digits=12, decimal_places=2)
    discount_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    penalty_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    line_total = models.DecimalField(max_digits=12, decimal_places=2)


class Payment(TimeStampedModel):
    class Method(models.TextChoices):
        TELEBIRR = "telebirr", "Telebirr"
        CBE_BIRR = "cbe_birr", "CBE Birr"
        AWASH = "awash", "Awash"
        CHAPA = "chapa", "Chapa"
        BANK = "bank_transfer", "Bank transfer"
        CASH = "cash", "Cash"
        CARD = "card", "Card"
        OTHER = "other", "Other"
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SUCCESSFUL = "successful", "Successful"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"
        REFUNDED = "refunded", "Refunded"

    payment_number = models.CharField(max_length=40, unique=True)
    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name="payments")
    amount = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    currency = models.CharField(max_length=3, default="ETB")
    method = models.CharField(max_length=20, choices=Method.choices)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.PENDING, db_index=True)
    provider = models.CharField(max_length=50, blank=True)
    provider_reference = models.CharField(max_length=160, blank=True, db_index=True)
    idempotency_key = models.CharField(max_length=100, unique=True)
    initiated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="initiated_payments")
    confirmed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="confirmed_payments")
    confirmed_at = models.DateTimeField(null=True, blank=True)
    failure_code = models.CharField(max_length=80, blank=True)
    provider_payload = models.JSONField(default=dict, blank=True)
    class Meta:
        indexes = [models.Index(fields=["method", "status", "created_at"])]
        constraints = [
            models.UniqueConstraint(
                fields=["provider", "provider_reference"],
                condition=~models.Q(provider_reference=""),
                name="unique_payment_provider_reference",
            ),
        ]


class PaymentProviderAttempt(TimeStampedModel):
    class Status(models.TextChoices):
        STARTED = "started", "Started"
        CHECKOUT_READY = "checkout_ready", "Checkout ready"
        FAILED = "failed", "Failed"
        RECONFIRMED = "reconfirmed", "Reconfirmed"

    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name="provider_attempts")
    provider = models.CharField(max_length=50, db_index=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.STARTED, db_index=True)
    provider_reference = models.CharField(max_length=160, blank=True, db_index=True)
    checkout_url = models.URLField(max_length=1000, blank=True)
    request_fingerprint = models.CharField(max_length=64)
    response_summary = models.JSONField(default=dict, blank=True)
    error_code = models.CharField(max_length=80, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["payment", "provider", "status"])]


class PaymentWebhookEvent(TimeStampedModel):
    """Immutable provider evidence. Payload is encrypted before persistence."""

    provider = models.CharField(max_length=50, db_index=True)
    event_id = models.CharField(max_length=200)
    payment = models.ForeignKey(Payment, null=True, blank=True, on_delete=models.PROTECT, related_name="webhook_events")
    payload_sha256 = models.CharField(max_length=64)
    payload_encrypted = models.TextField(blank=True)
    signature_valid = models.BooleanField(default=False)
    provider_reference = models.CharField(max_length=160, blank=True, db_index=True)
    canonical_status = models.CharField(max_length=40, blank=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, blank=True)
    outcome = models.CharField(max_length=40, db_index=True)
    error_code = models.CharField(max_length=80, blank=True)
    received_at = models.DateTimeField(auto_now_add=True)
    reconfirmed_at = models.DateTimeField(null=True, blank=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-received_at"]
        constraints = [models.UniqueConstraint(fields=["provider", "event_id"], name="unique_provider_webhook_event")]
        indexes = [models.Index(fields=["provider", "outcome", "received_at"])]

    def save(self, *args, **kwargs):
        if self.pk and PaymentWebhookEvent.objects.filter(pk=self.pk).exists():
            raise ValidationError("Payment webhook evidence is immutable.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Payment webhook evidence is immutable.")


class Receipt(TimeStampedModel):
    receipt_number = models.CharField(max_length=40, unique=True)
    payment = models.OneToOneField(Payment, on_delete=models.PROTECT, related_name="receipt")
    student = models.ForeignKey("students.Student", on_delete=models.PROTECT, related_name="receipts")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    remaining_balance = models.DecimalField(max_digits=12, decimal_places=2)
    issued_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="issued_receipts")
    issued_at = models.DateTimeField(auto_now_add=True)
    verification_token_hash = models.CharField(max_length=64, unique=True)


class Refund(TimeStampedModel):
    class Status(models.TextChoices):
        REQUESTED = "requested", "Requested"
        APPROVED = "approved", "Approved"
        PROCESSED = "processed", "Processed"
        REJECTED = "rejected", "Rejected"
    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name="refunds")
    amount = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    reason = models.TextField()
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.REQUESTED)
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="requested_refunds")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="approved_refunds")
    provider_reference = models.CharField(max_length=160, blank=True)
