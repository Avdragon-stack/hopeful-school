import hashlib
import json
import secrets
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework import permissions, status
from rest_framework.decorators import action
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema

from apps.accounts.permissions import HasAccessPermission, user_role_codes
from apps.academics.models import AcademicYear
from apps.students.models import Student
from apps.core.api import AuditedModelViewSet
from apps.core.services import record_audit
from .models import FeeStructure, FeeType, Invoice, Payment, PaymentProviderAttempt, Receipt
from .serializers import (
    DigitalPaymentInitiateSerializer, FeeStructureSerializer, FeeTypeSerializer, InvoiceCreateSerializer,
    InvoiceSerializer, PaymentInitiationSerializer, PaymentSerializer, ReceiptSerializer,
)
from .services import (
    PaymentInitiationInProgress, ProviderUnavailable, confirm_payment_from_verified_provider,
    process_verified_webhook, provider_for, provider_list,
)

FINANCE_ROLES = {"super-administrator", "admin", "school-owner", "accountant", "cashier"}


class PaymentWebhookTooLarge(APIException):
    status_code = status.HTTP_413_REQUEST_ENTITY_TOO_LARGE
    default_code = "payment_webhook_too_large"
    default_detail = "Payment webhook evidence exceeds the 64 KiB limit."


def scope_financial_queryset(queryset, user):
    roles = user_role_codes(user)
    if user.is_superuser or roles & FINANCE_ROLES:
        return queryset
    if "parent-guardian" in roles:
        return queryset.filter(invoice__student__guardian_links__guardian__user=user).distinct() if queryset.model is Payment else queryset.filter(student__guardian_links__guardian__user=user).distinct()
    if "student" in roles:
        return queryset.filter(invoice__student__user=user) if queryset.model is Payment else queryset.filter(student__user=user)
    return queryset.none()


class FeeTypeViewSet(AuditedModelViewSet):
    queryset = FeeType.objects.all()
    serializer_class = FeeTypeSerializer
    permission_module = "fees"
    search_fields = ("code", "name")


class FeeStructureViewSet(AuditedModelViewSet):
    queryset = FeeStructure.objects.select_related("academic_year", "grade", "fee_type")
    serializer_class = FeeStructureSerializer
    permission_module = "fees"
    filterset_fields = ("academic_year", "grade", "fee_type")


class InvoiceViewSet(AuditedModelViewSet):
    http_method_names = ["get", "post", "patch", "head", "options"]
    queryset = Invoice.objects.select_related("student", "academic_year").prefetch_related("items")
    serializer_class = InvoiceSerializer
    permission_module = "payments"
    filterset_fields = ("academic_year", "student", "status", "currency")
    search_fields = ("invoice_number", "student__student_id", "student__first_name", "student__last_name")
    ordering_fields = ("issue_date", "due_date", "total", "balance", "created_at")

    def get_queryset(self):
        return scope_financial_queryset(super().get_queryset(), self.request.user)

    def get_serializer_class(self):
        return InvoiceCreateSerializer if self.action == "create" else InvoiceSerializer

    def perform_create(self, serializer):
        instance = serializer.save()
        record_audit(self.request, "invoice.issue", instance)

    @extend_schema(responses=OpenApiTypes.OBJECT)
    @action(detail=False, methods=["get"], permission_code="payments.create")
    def creation_options(self, request):
        return Response({
            "students": list(Student.objects.filter(status=Student.Status.ACTIVE).values("id", "student_id", "first_name", "middle_name", "last_name").order_by("first_name", "middle_name", "last_name")),
            "academic_years": list(AcademicYear.objects.filter(status__in=[AcademicYear.Status.PLANNED, AcademicYear.Status.OPEN]).values("id", "name", "is_current").order_by("-is_current", "-start_date")),
            "fee_types": list(FeeType.objects.filter(is_active=True).values("id", "code", "name").order_by("name")),
        })


class PaymentProviderStatusView(APIView):
    permission_classes = [HasAccessPermission]
    permission_code = "payments.view"

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request):
        return Response({
            "providers": provider_list(),
            "confirmation_policy": "signed_webhook_plus_provider_api_reconfirmation",
        })


class PaymentViewSet(AuditedModelViewSet):
    http_method_names = ["get", "post", "head", "options"]
    queryset = Payment.objects.select_related("invoice__student")
    serializer_class = PaymentSerializer
    permission_module = "payments"
    filterset_fields = ("status", "method", "invoice", "currency")
    search_fields = ("payment_number", "provider_reference", "invoice__invoice_number", "invoice__student__student_id")
    ordering_fields = ("created_at", "amount")

    def get_queryset(self):
        return scope_financial_queryset(super().get_queryset(), self.request.user)

    def perform_create(self, serializer):
        instance = serializer.save(
            payment_number=f"PAY-MANUAL-{timezone.now():%Y%m%d}-{secrets.token_hex(5).upper()}",
            provider="", initiated_by=self.request.user,
        )
        record_audit(self.request, "payment.initiate", instance)

    @action(detail=False, methods=["post"], permission_code="payments.initiate")
    def initiate_digital(self, request):
        payload = DigitalPaymentInitiateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        provider = provider_for(data["provider"])
        if not provider.configured:
            raise ProviderUnavailable(f"{provider.display_name} is awaiting secure merchant configuration. No payment was taken.")
        return_url = f"{settings.FRONTEND_URL.rstrip('/')}/finance?payment=return"

        with transaction.atomic():
            invoice = scope_financial_queryset(
                Invoice.objects.select_for_update().select_related("student"), request.user,
            ).filter(pk=data["invoice"]).first()
            if not invoice:
                raise ValidationError({"invoice": "This invoice is unavailable."})
            if invoice.status in {Invoice.Status.PAID, Invoice.Status.VOID} or invoice.balance <= 0:
                raise ValidationError({"invoice": "This invoice has no payable balance."})
            if data["amount"] > invoice.balance:
                raise ValidationError({"amount": "Payment exceeds the invoice balance."})
            if invoice.currency.upper() != "ETB":
                raise ValidationError({"invoice": "The selected provider flow currently supports ETB invoices only."})
            existing = Payment.objects.filter(idempotency_key=data["idempotency_key"]).select_related("invoice__student").first()
            reused = bool(existing)
            if existing:
                if (
                    existing.invoice_id != invoice.id or existing.amount != data["amount"] or
                    existing.provider != data["provider"] or existing.currency != invoice.currency
                ):
                    raise ValidationError({"idempotency_key": "This key was already used for different payment details."})
                payment = existing
                ready = payment.provider_attempts.filter(status=PaymentProviderAttempt.Status.CHECKOUT_READY).first()
                if ready:
                    return Response(PaymentInitiationSerializer({
                        "payment": payment, "checkout_url": ready.checkout_url,
                        "provider_reference": ready.provider_reference, "reused": True,
                    }).data)
                if payment.provider_attempts.filter(status=PaymentProviderAttempt.Status.STARTED).exists():
                    raise PaymentInitiationInProgress()
            else:
                payment = Payment.objects.create(
                    payment_number=f"PAY-{timezone.now():%Y%m%d}-{secrets.token_hex(5).upper()}",
                    invoice=invoice, amount=data["amount"], currency=invoice.currency,
                    method=data["provider"], provider=data["provider"], status=Payment.Status.PENDING,
                    idempotency_key=data["idempotency_key"], initiated_by=request.user,
                )
            fingerprint = hashlib.sha256(json.dumps({
                "payment": payment.payment_number, "amount": str(payment.amount),
                "currency": payment.currency, "provider": payment.provider,
            }, sort_keys=True).encode()).hexdigest()
            attempt = PaymentProviderAttempt.objects.create(
                payment=payment, provider=payment.provider, request_fingerprint=fingerprint,
            )

        # Third-party I/O is deliberately outside the invoice transaction.
        webhook_url = f"{settings.PUBLIC_API_URL}/payments/webhooks/{payment.provider}/"
        try:
            result = provider.initiate(payment, return_url, webhook_url)
        except Exception as exc:
            PaymentProviderAttempt.objects.filter(pk=attempt.pk).update(
                status=PaymentProviderAttempt.Status.FAILED,
                error_code=str(getattr(exc, "default_code", exc.__class__.__name__))[:80],
                completed_at=timezone.now(),
            )
            raise

        with transaction.atomic():
            payment = Payment.objects.select_for_update().get(pk=payment.pk)
            attempt = PaymentProviderAttempt.objects.select_for_update().get(pk=attempt.pk)
            payment.provider_reference = result.provider_reference
            payment.provider_payload = {"checkout_created": True}
            payment.save(update_fields=["provider_reference", "provider_payload", "updated_at"])
            attempt.status = PaymentProviderAttempt.Status.CHECKOUT_READY
            attempt.provider_reference = result.provider_reference
            attempt.checkout_url = result.checkout_url
            attempt.response_summary = result.response_summary
            attempt.completed_at = timezone.now()
            attempt.save(update_fields=[
                "status", "provider_reference", "checkout_url", "response_summary", "completed_at", "updated_at",
            ])
            record_audit(request, "payment.digital.initiate", payment)
        return Response(PaymentInitiationSerializer({
            "payment": payment, "checkout_url": result.checkout_url,
            "provider_reference": result.provider_reference, "reused": reused,
        }).data, status=status.HTTP_200_OK if reused else status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], permission_code="payments.create")
    def confirm_cash(self, request, pk=None):
        payment = self.get_object()
        if payment.method != Payment.Method.CASH:
            raise ValidationError("Only an authorized cash collection can be confirmed here; digital payments require a verified provider webhook and API reconfirmation.")
        receipt = confirm_payment_from_verified_provider(
            payment=payment,
            provider_reference=f"CASH-{timezone.now():%Y%m%d%H%M%S}-{secrets.token_hex(3).upper()}",
            payload={"confirmation_source": "authorized_cashier", "confirmed_by": str(request.user.id)},
        )
        payment.refresh_from_db()
        payment.confirmed_by = request.user
        payment.save(update_fields=["confirmed_by", "updated_at"])
        record_audit(request, "payment.cash.confirm", payment)
        return Response(ReceiptSerializer(receipt).data)


class PaymentWebhookView(APIView):
    authentication_classes = []
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "payment_webhook"

    @extend_schema(request=OpenApiTypes.BINARY, responses=OpenApiTypes.OBJECT, auth=[])
    def post(self, request, provider):
        try:
            declared_size = int(request.META.get("CONTENT_LENGTH", "0") or 0)
        except ValueError:
            raise PaymentWebhookTooLarge()
        if declared_size > 64 * 1024 or len(request.body) > 64 * 1024:
            raise PaymentWebhookTooLarge()
        event, receipt, created = process_verified_webhook(
            provider_code=provider, raw_body=request.body,
            headers={key.lower(): value for key, value in request.headers.items()},
        )
        return Response({
            "accepted": True,
            "duplicate": not created,
            "outcome": event.outcome,
            "receipt_number": receipt.receipt_number if receipt else None,
        })


class ReceiptViewSet(AuditedModelViewSet):
    http_method_names = ["get", "head", "options"]
    queryset = Receipt.objects.select_related("payment", "student", "issued_by")
    serializer_class = ReceiptSerializer
    permission_code = "payments.view"
    filterset_fields = ("student",)
    search_fields = ("receipt_number", "payment__provider_reference", "student__student_id")

    def get_queryset(self):
        return scope_financial_queryset(super().get_queryset(), self.request.user)
