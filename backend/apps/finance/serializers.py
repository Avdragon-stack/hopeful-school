import secrets
from decimal import Decimal

from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from apps.academics.models import AcademicYear
from apps.students.models import Student
from .models import Discount, FeeStructure, FeeType, Invoice, InvoiceItem, Payment, Receipt, Refund, Scholarship

class FeeTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = FeeType
        exclude = ("deleted_at",)

class FeeStructureSerializer(serializers.ModelSerializer):
    class Meta:
        model = FeeStructure
        fields = "__all__"

class InvoiceItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = InvoiceItem
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

class InvoiceSerializer(serializers.ModelSerializer):
    items = InvoiceItemSerializer(many=True, read_only=True)
    student_name = serializers.CharField(source="student.full_name", read_only=True)
    class Meta:
        model = Invoice
        exclude = ("deleted_at",)
        read_only_fields = (
            "id", "created_at", "updated_at", "invoice_number", "subtotal", "discount_total", "penalty_total",
            "total", "paid_total", "balance", "status",
        )

    def validate(self, attrs):
        if self.instance and self.instance.payments.exists():
            for field in ("student", "academic_year", "currency"):
                if field in attrs and attrs[field] != getattr(self.instance, field):
                    raise serializers.ValidationError({field: "This field cannot change after payment activity exists."})
        return attrs


class InvoiceLineInputSerializer(serializers.Serializer):
    fee_type = serializers.PrimaryKeyRelatedField(queryset=FeeType.objects.filter(is_active=True))
    description = serializers.CharField(max_length=200)
    quantity = serializers.DecimalField(max_digits=8, decimal_places=2, min_value=Decimal("0.01"), default=Decimal("1"))
    unit_amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))
    discount_amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0"), default=Decimal("0"))
    penalty_amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0"), default=Decimal("0"))

    def validate(self, attrs):
        base = attrs["quantity"] * attrs["unit_amount"]
        if attrs["discount_amount"] > base:
            raise serializers.ValidationError({"discount_amount": "A line discount cannot exceed its base amount."})
        return attrs


class InvoiceCreateSerializer(serializers.Serializer):
    student = serializers.PrimaryKeyRelatedField(queryset=Student.objects.filter(status=Student.Status.ACTIVE))
    academic_year = serializers.PrimaryKeyRelatedField(queryset=AcademicYear.objects.filter(status__in=[AcademicYear.Status.PLANNED, AcademicYear.Status.OPEN]))
    issue_date = serializers.DateField(default=timezone.localdate)
    due_date = serializers.DateField()
    currency = serializers.CharField(min_length=3, max_length=3, default="ETB")
    note = serializers.CharField(max_length=4000, required=False, allow_blank=True)
    line_items = InvoiceLineInputSerializer(many=True, allow_empty=False)

    def validate_currency(self, value):
        value = value.upper()
        if value != "ETB":
            raise serializers.ValidationError("New Academy invoices currently use ETB.")
        return value

    def validate(self, attrs):
        if attrs["due_date"] < attrs["issue_date"]:
            raise serializers.ValidationError({"due_date": "Due date cannot precede the issue date."})
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        lines = validated_data.pop("line_items")
        subtotal = sum((line["quantity"] * line["unit_amount"] for line in lines), Decimal("0"))
        discount_total = sum((line["discount_amount"] for line in lines), Decimal("0"))
        penalty_total = sum((line["penalty_amount"] for line in lines), Decimal("0"))
        total = subtotal - discount_total + penalty_total
        if total <= 0:
            raise serializers.ValidationError({"line_items": "Invoice total must be greater than zero."})
        invoice = Invoice.objects.create(
            invoice_number=f"INV-{timezone.now():%Y%m%d}-{secrets.token_hex(5).upper()}",
            subtotal=subtotal, discount_total=discount_total, penalty_total=penalty_total,
            total=total, paid_total=Decimal("0"), balance=total, status=Invoice.Status.ISSUED,
            **validated_data,
        )
        InvoiceItem.objects.bulk_create([
            InvoiceItem(
                invoice=invoice, fee_type=line["fee_type"], description=line["description"],
                quantity=line["quantity"], unit_amount=line["unit_amount"],
                discount_amount=line["discount_amount"], penalty_amount=line["penalty_amount"],
                line_total=line["quantity"] * line["unit_amount"] - line["discount_amount"] + line["penalty_amount"],
            ) for line in lines
        ])
        return invoice

    def to_representation(self, instance):
        return InvoiceSerializer(instance, context=self.context).data


class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        exclude = ("provider_payload",)
        read_only_fields = (
            "id", "created_at", "updated_at", "payment_number", "status", "provider",
            "provider_reference", "confirmed_by", "confirmed_at", "failure_code", "initiated_by",
        )

    def validate(self, attrs):
        digital_methods = {Payment.Method.TELEBIRR, Payment.Method.CBE_BIRR, Payment.Method.AWASH, Payment.Method.CHAPA}
        if not self.instance and attrs.get("method") in digital_methods:
            raise serializers.ValidationError({"method": "Digital payments must use the secure provider-initiation endpoint."})
        if attrs.get("currency", "ETB").upper() != attrs["invoice"].currency.upper():
            raise serializers.ValidationError({"currency": "Payment and invoice currencies must match."})
        if attrs.get("amount") and attrs["amount"] > attrs["invoice"].balance:
            raise serializers.ValidationError({"amount": "Payment exceeds the invoice balance."})
        return attrs

class DigitalPaymentInitiateSerializer(serializers.Serializer):
    invoice = serializers.UUIDField()
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))
    provider = serializers.ChoiceField(choices=["telebirr", "cbe_birr", "awash", "chapa"])
    idempotency_key = serializers.CharField(min_length=16, max_length=100)


class PaymentInitiationSerializer(serializers.Serializer):
    payment = PaymentSerializer()
    checkout_url = serializers.URLField()
    provider_reference = serializers.CharField()
    reused = serializers.BooleanField()


class ReceiptSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source="student.full_name", read_only=True)
    method = serializers.CharField(source="payment.get_method_display", read_only=True)
    class Meta:
        model = Receipt
        exclude = ("verification_token_hash",)
        read_only_fields = tuple(
            field.name for field in Receipt._meta.fields if field.name != "verification_token_hash"
        )

class DiscountSerializer(serializers.ModelSerializer):
    class Meta:
        model = Discount
        fields = "__all__"

class ScholarshipSerializer(serializers.ModelSerializer):
    class Meta:
        model = Scholarship
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at", "approved_by")

class RefundSerializer(serializers.ModelSerializer):
    class Meta:
        model = Refund
        fields = "__all__"
        read_only_fields = (
            "id", "created_at", "updated_at", "status", "requested_by", "approved_by", "provider_reference",
        )
