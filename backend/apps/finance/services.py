import hashlib
import hmac
import json
import secrets
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q, Sum
from django.utils import timezone
from rest_framework.exceptions import APIException, ValidationError

from apps.accounts.models import User
from apps.communications.models import Notification
from apps.core.encryption import encrypt_value
from .models import Invoice, Payment, PaymentProviderAttempt, PaymentWebhookEvent, Receipt


class ProviderUnavailable(APIException):
    status_code = 503
    default_code = "payment_provider_unavailable"
    default_detail = "This payment provider is not configured. No payment was taken."


class ProviderVerificationError(APIException):
    status_code = 400
    default_code = "payment_provider_verification_failed"
    default_detail = "Payment provider evidence could not be verified."


class PaymentInitiationInProgress(APIException):
    status_code = 409
    default_code = "payment_initiation_in_progress"
    default_detail = "This idempotent payment request is already being initialized. Retry shortly."


@dataclass(frozen=True)
class InitiationResult:
    provider_reference: str
    checkout_url: str
    response_summary: dict


@dataclass(frozen=True)
class WebhookClaim:
    event_id: str
    provider_reference: str
    merchant_reference: str


@dataclass(frozen=True)
class CanonicalPaymentStatus:
    provider_reference: str
    merchant_reference: str
    status: str
    amount: Decimal
    currency: str
    response_summary: dict


class PaymentProvider:
    """Fail-closed provider contract: signed webhook plus API reconfirmation."""

    name = "base"
    display_name = "Payment provider"
    priority = 99
    signature_header = "x-provider-signature"

    @property
    def configured(self) -> bool:
        return False

    def public_status(self) -> dict:
        return {
            "code": self.name, "name": self.display_name, "priority": self.priority,
            "configured": self.configured, "available": self.configured,
        }

    def initiate(self, payment: Payment, return_url: str, webhook_url: str = "") -> InitiationResult:
        raise ProviderUnavailable()

    def verify_webhook(self, raw_body: bytes, headers: dict) -> WebhookClaim:
        raise ProviderUnavailable()

    def reconfirm(self, provider_reference: str) -> CanonicalPaymentStatus:
        raise ProviderUnavailable()


class _NoRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_PROVIDER_HTTP = build_opener(_NoRedirectHandler)


class ConfiguredJSONProvider(PaymentProvider):
    """
    Configurable connector used after merchant onboarding.

    The provider contract must expose JSON initialization and verification endpoints,
    a bearer credential, and an HMAC-SHA256 signature over the exact webhook bytes.
    Provider-specific field aliases are normalized here. Deployments must validate the
    current bank/wallet contract in sandbox before setting these environment values.
    """

    def __init__(self, *, name: str, display_name: str, priority: int, prefix: str, signature_header: str):
        self.name = name
        self.display_name = display_name
        self.priority = priority
        self.prefix = prefix
        self.signature_header = signature_header.lower()

    def _setting(self, suffix: str) -> str:
        return str(getattr(settings, f"{self.prefix}_{suffix}", "") or "").strip()

    @property
    def configured(self) -> bool:
        api_key = self._setting("API_KEY")
        initiate_url = self._setting("INITIATE_URL")
        verify_template = self._setting("VERIFY_URL_TEMPLATE")
        webhook_secret = self._setting("WEBHOOK_SECRET")
        return bool(
            api_key and len(webhook_secret) >= 16 and
            self._valid_https_url(initiate_url) and
            verify_template.count("{reference}") == 1 and
            self._valid_https_url(verify_template.replace("{reference}", "reference"))
        )

    @staticmethod
    def _valid_https_url(url: str) -> bool:
        parsed = urlsplit(url)
        return bool(
            parsed.scheme == "https" and parsed.hostname and
            not parsed.username and not parsed.password and not parsed.fragment
        )

    def _headers(self) -> dict:
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        api_key = self._setting("API_KEY")
        scheme = self._setting("AUTH_SCHEME") or "Bearer"
        headers["Authorization"] = f"{scheme} {api_key}"
        merchant_id = self._setting("MERCHANT_ID")
        if merchant_id:
            headers["X-Merchant-Id"] = merchant_id
        return headers

    def _json_request(self, url: str, *, method: str = "GET", payload: dict | None = None) -> dict:
        if not self.configured:
            raise ProviderUnavailable(f"{self.display_name} is not configured. No payment was taken.")
        if not self._valid_https_url(url):
            raise ProviderUnavailable(f"{self.display_name} endpoint is not a valid HTTPS URL.")
        body = json.dumps(payload, separators=(",", ":")).encode() if payload is not None else None
        try:
            request = Request(url, data=body, headers=self._headers(), method=method)
            with _PROVIDER_HTTP.open(request, timeout=15) as response:
                if response.status < 200 or response.status >= 300:
                    raise ProviderUnavailable(f"{self.display_name} returned an unavailable response.")
                declared_size = int(response.headers.get("Content-Length", "0") or 0)
                if declared_size > 1_000_000:
                    raise ValueError("Provider response exceeds the safe limit")
                raw_response = response.read(1_000_001)
                if len(raw_response) > 1_000_000:
                    raise ValueError("Provider response exceeds the safe limit")
                result = json.loads(raw_response.decode())
        except (HTTPError, URLError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
            raise ProviderUnavailable(f"{self.display_name} could not be reached safely. No payment was confirmed.") from exc
        if not isinstance(result, dict):
            raise ProviderUnavailable(f"{self.display_name} returned an invalid response.")
        return result

    @staticmethod
    def _value(data: dict, *paths: str):
        for path in paths:
            value = data
            for part in path.split("."):
                if not isinstance(value, dict) or part not in value:
                    value = None
                    break
                value = value[part]
            if value not in (None, ""):
                return value
        return None

    def initiate(self, payment: Payment, return_url: str, webhook_url: str = "") -> InitiationResult:
        if not self.configured:
            raise ProviderUnavailable(f"{self.display_name} is not configured. No payment was taken.")
        payload = {
            "merchant_reference": payment.payment_number,
            "tx_ref": payment.payment_number,
            "amount": str(payment.amount),
            "currency": payment.currency,
            "description": f"Hopeful Generation Academy invoice {payment.invoice.invoice_number}",
            "return_url": return_url,
            "callback_url": webhook_url,
            "customer": {
                "name": payment.invoice.student.full_name,
                "email": payment.invoice.student.email or "payments@hopefulgeneration.edu.et",
                "phone": payment.invoice.student.phone,
            },
        }
        response = self._json_request(self._setting("INITIATE_URL"), method="POST", payload=payload)
        checkout_url = self._value(response, "checkout_url", "payment_url", "data.checkout_url", "data.payment_url")
        reference = self._value(response, "reference", "transaction_id", "data.reference", "data.transaction_id", "data.tx_ref")
        if not checkout_url or not self._valid_https_url(str(checkout_url)) or not reference:
            raise ProviderUnavailable(f"{self.display_name} did not return a secure checkout URL and reference.")
        reference = str(reference)
        if len(reference) > 160:
            raise ProviderUnavailable(f"{self.display_name} returned an invalid transaction reference.")
        return InitiationResult(
            provider_reference=reference, checkout_url=str(checkout_url),
            response_summary={"accepted": True, "provider_status": str(self._value(response, "status", "data.status") or "accepted")[:40]},
        )

    def verify_webhook(self, raw_body: bytes, headers: dict) -> WebhookClaim:
        if not self.configured:
            raise ProviderUnavailable(f"{self.display_name} is not configured.")
        signature_header = (self._setting("SIGNATURE_HEADER") or self.signature_header).lower()
        supplied = str(headers.get(signature_header, ""))
        expected = hmac.new(self._setting("WEBHOOK_SECRET").encode(), raw_body, hashlib.sha256).hexdigest()
        normalized = supplied.removeprefix("sha256=").strip().lower()
        if not normalized or not hmac.compare_digest(normalized, expected.lower()):
            raise ProviderVerificationError("Webhook signature is invalid.", code="invalid_webhook_signature")
        try:
            payload = json.loads(raw_body.decode())
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ProviderVerificationError("Webhook payload is invalid JSON.", code="invalid_webhook_payload") from exc
        event_id = self._value(payload, "event_id", "id", "data.event_id", "data.id", "data.transaction_id")
        reference = self._value(payload, "reference", "transaction_reference", "data.reference", "data.transaction_id", "data.tx_ref")
        merchant_reference = self._value(payload, "merchant_reference", "tx_ref", "payment_number", "data.merchant_reference", "data.tx_ref")
        if not event_id or not reference:
            raise ProviderVerificationError("Webhook identifiers are missing.", code="missing_webhook_identifiers")
        event_id, reference, merchant_reference = str(event_id), str(reference), str(merchant_reference or "")
        if len(event_id) > 200 or len(reference) > 160 or len(merchant_reference) > 80:
            raise ProviderVerificationError("Webhook identifiers exceed safe limits.", code="invalid_webhook_identifiers")
        return WebhookClaim(event_id, reference, merchant_reference)

    def reconfirm(self, provider_reference: str) -> CanonicalPaymentStatus:
        template = self._setting("VERIFY_URL_TEMPLATE")
        if template.count("{reference}") != 1 or not provider_reference or len(provider_reference) > 160:
            raise ProviderUnavailable(f"{self.display_name} verification endpoint is invalid.")
        url = template.replace("{reference}", quote(provider_reference, safe=""))
        if not self._valid_https_url(url):
            raise ProviderUnavailable(f"{self.display_name} verification endpoint is invalid.")
        response = self._json_request(url)
        raw_status = str(self._value(response, "status", "data.status", "transaction.status") or "").lower()
        success_values = {value.strip().lower() for value in (self._setting("SUCCESS_STATUSES") or "success,successful,completed,paid").split(",") if value.strip()}
        canonical = "successful" if raw_status in success_values else raw_status or "unknown"
        reference = self._value(response, "reference", "transaction_id", "data.reference", "data.transaction_id", "data.tx_ref")
        merchant_reference = self._value(response, "merchant_reference", "tx_ref", "data.merchant_reference", "data.tx_ref")
        amount = self._value(response, "amount", "data.amount", "transaction.amount")
        currency = self._value(response, "currency", "data.currency", "transaction.currency")
        try:
            amount_value = Decimal(str(amount))
        except (InvalidOperation, TypeError) as exc:
            raise ProviderVerificationError("Provider reconfirmation amount is invalid.", code="invalid_provider_amount") from exc
        reference, merchant_reference, currency = str(reference or ""), str(merchant_reference or ""), str(currency or "").upper()
        if not amount_value.is_finite() or amount_value <= 0:
            raise ProviderVerificationError("Provider reconfirmation amount is invalid.", code="invalid_provider_amount")
        if (
            not reference or not merchant_reference or len(reference) > 160 or
            len(merchant_reference) > 80 or len(currency) != 3
        ):
            raise ProviderVerificationError("Provider reconfirmation fields are incomplete.", code="incomplete_provider_confirmation")
        return CanonicalPaymentStatus(
            provider_reference=reference, merchant_reference=merchant_reference, status=canonical,
            amount=amount_value, currency=currency,
            response_summary={"status": raw_status, "verified": True},
        )


class UnconfiguredProvider(PaymentProvider):
    def __init__(self, name="unconfigured", display_name="Payment provider", priority=99):
        self.name, self.display_name, self.priority = name, display_name, priority


class TelebirrProvider(ConfiguredJSONProvider):
    def __init__(self):
        super().__init__(name="telebirr", display_name="Telebirr", priority=1, prefix="TELEBIRR", signature_header="x-telebirr-signature")


class CBEBirrProvider(ConfiguredJSONProvider):
    def __init__(self):
        super().__init__(name="cbe_birr", display_name="CBE Birr", priority=2, prefix="CBE_BIRR", signature_header="x-cbe-signature")


class AwashProvider(ConfiguredJSONProvider):
    def __init__(self):
        super().__init__(name="awash", display_name="Awash Bank", priority=3, prefix="AWASH", signature_header="x-awash-signature")


class ChapaProvider(ConfiguredJSONProvider):
    def __init__(self):
        super().__init__(name="chapa", display_name="Chapa", priority=4, prefix="CHAPA", signature_header="x-chapa-signature")


PROVIDERS = {
    "telebirr": TelebirrProvider(),
    "cbe_birr": CBEBirrProvider(),
    "awash": AwashProvider(),
    "chapa": ChapaProvider(),
}


def provider_list() -> list[dict]:
    return sorted((provider.public_status() for provider in PROVIDERS.values()), key=lambda item: item["priority"])


def provider_for(code: str) -> PaymentProvider:
    provider = PROVIDERS.get(code)
    if not provider:
        raise ValidationError({"provider": "Unsupported payment provider."})
    return provider


def _notify_payment(payment: Payment, receipt: Receipt) -> None:
    approvers = User.objects.filter(
        Q(is_superuser=True) | Q(role_links__is_active=True, role_links__role__permission_links__permission__code__in=["payments.view", "reports.view"]),
        is_active=True, account_status=User.AccountStatus.ACTIVE,
    ).distinct()
    Notification.objects.bulk_create([
        Notification(
            recipient=user, notification_type="payment_confirmed", title="Payment confirmed",
            message=f"{payment.currency} {payment.amount} confirmed via {payment.provider or payment.method}. Receipt {receipt.receipt_number}.",
            action_url="/finance",
        ) for user in approvers
    ])


@transaction.atomic
def confirm_payment_from_verified_provider(*, payment: Payment, provider_reference: str, payload: dict) -> Receipt:
    """Atomically apply an already authoritative provider or authorized cash result."""

    payment = Payment.objects.select_for_update().select_related("invoice__student").get(pk=payment.pk)
    if payment.status == Payment.Status.SUCCESSFUL:
        return payment.receipt
    if payment.status != Payment.Status.PENDING:
        raise ValidationError("Only pending payments can be confirmed.")
    invoice = Invoice.objects.select_for_update().get(pk=payment.invoice_id)
    if payment.amount > invoice.balance:
        raise ValidationError("Payment exceeds the invoice balance.")
    duplicate = Payment.objects.select_for_update().filter(
        provider=payment.provider, provider_reference=provider_reference,
    ).exclude(pk=payment.pk).exists()
    if provider_reference and duplicate:
        raise ValidationError("This provider transaction has already been credited.")
    payment.status = Payment.Status.SUCCESSFUL
    payment.provider_reference = provider_reference
    payment.provider_payload = payload
    payment.confirmed_at = timezone.now()
    payment.save(update_fields=["status", "provider_reference", "provider_payload", "confirmed_at", "updated_at"])
    paid = invoice.payments.filter(status=Payment.Status.SUCCESSFUL).aggregate(total=Sum("amount"))["total"] or Decimal("0")
    invoice.paid_total = paid
    invoice.balance = max(invoice.total - paid, Decimal("0"))
    invoice.status = Invoice.Status.PAID if invoice.balance == 0 else Invoice.Status.PARTIAL
    invoice.save(update_fields=["paid_total", "balance", "status", "updated_at"])
    raw_token = secrets.token_urlsafe(32)
    receipt = Receipt.objects.create(
        receipt_number=f"RCT-{timezone.now():%Y%m%d}-{str(payment.id)[:8].upper()}", payment=payment,
        student=invoice.student, amount=payment.amount, remaining_balance=invoice.balance,
        issued_by=payment.initiated_by,
        verification_token_hash=hashlib.sha256(raw_token.encode()).hexdigest(),
    )
    receipt.verification_token = raw_token
    _notify_payment(payment, receipt)
    return receipt


def process_verified_webhook(*, provider_code: str, raw_body: bytes, headers: dict) -> tuple[PaymentWebhookEvent, Receipt | None, bool]:
    provider = provider_for(provider_code)
    body_hash = hashlib.sha256(raw_body).hexdigest()
    try:
        claim = provider.verify_webhook(raw_body, {str(k).lower(): v for k, v in headers.items()})
    except (ProviderVerificationError, ProviderUnavailable) as exc:
        # Invalid evidence is retained without exposing plaintext payload data.
        PaymentWebhookEvent.objects.get_or_create(
            provider=provider_code, event_id=f"invalid-{body_hash}",
            defaults={
                "payload_sha256": body_hash, "payload_encrypted": encrypt_value(raw_body.decode(errors="replace")),
                "signature_valid": False, "outcome": "rejected", "error_code": getattr(exc, "default_code", "verification_failed"),
                "processed_at": timezone.now(),
            },
        )
        if isinstance(exc, ProviderUnavailable):
            raise
        raise ProviderVerificationError("Webhook signature or payload is invalid.", code="invalid_webhook_evidence") from exc

    existing = PaymentWebhookEvent.objects.filter(provider=provider_code, event_id=claim.event_id).select_related("payment").first()
    if existing:
        receipt = existing.payment.receipt if existing.payment and existing.payment.status == Payment.Status.SUCCESSFUL else None
        return existing, receipt, False

    # Never hold a database lock while contacting a third party.
    canonical = provider.reconfirm(claim.provider_reference)
    with transaction.atomic():
        existing = PaymentWebhookEvent.objects.select_for_update().filter(
            provider=provider_code, event_id=claim.event_id,
        ).select_related("payment").first()
        if existing:
            receipt = existing.payment.receipt if existing.payment and existing.payment.status == Payment.Status.SUCCESSFUL else None
            return existing, receipt, False
        payment = Payment.objects.select_for_update().select_related("invoice__student").filter(
            Q(payment_number=canonical.merchant_reference) | Q(provider_reference=canonical.provider_reference),
            provider=provider_code,
        ).first()
        # Locking the payment serializes duplicate callbacks for known transactions.
        existing = PaymentWebhookEvent.objects.filter(provider=provider_code, event_id=claim.event_id).select_related("payment").first()
        if existing:
            receipt = existing.payment.receipt if existing.payment and existing.payment.status == Payment.Status.SUCCESSFUL else None
            return existing, receipt, False
        error_code = ""
        outcome = "rejected"
        receipt = None
        if not payment:
            error_code = "unknown_payment"
        elif canonical.status != "successful":
            error_code = "provider_not_successful"
        elif canonical.provider_reference != claim.provider_reference:
            error_code = "reference_mismatch"
        elif canonical.merchant_reference != payment.payment_number:
            error_code = "merchant_reference_mismatch"
        elif canonical.amount != payment.amount:
            error_code = "amount_mismatch"
        elif canonical.currency != payment.currency.upper():
            error_code = "currency_mismatch"
        else:
            receipt = confirm_payment_from_verified_provider(
                payment=payment, provider_reference=canonical.provider_reference,
                payload={"provider_status": canonical.status, "evidence": "signed_webhook_plus_api_reconfirmation"},
            )
            outcome = "credited"
            PaymentProviderAttempt.objects.filter(payment=payment, provider=provider_code).update(
                status=PaymentProviderAttempt.Status.RECONFIRMED, completed_at=timezone.now(),
            )
        try:
            with transaction.atomic():
                event = PaymentWebhookEvent.objects.create(
                    provider=provider_code, event_id=claim.event_id, payment=payment,
                    payload_sha256=body_hash, payload_encrypted=encrypt_value(raw_body.decode(errors="replace")),
                    signature_valid=True, provider_reference=canonical.provider_reference,
                    canonical_status=canonical.status, amount=canonical.amount, currency=canonical.currency,
                    outcome=outcome, error_code=error_code, reconfirmed_at=timezone.now(), processed_at=timezone.now(),
                )
        except IntegrityError:
            event = PaymentWebhookEvent.objects.select_related("payment").get(provider=provider_code, event_id=claim.event_id)
            receipt = event.payment.receipt if event.payment and event.payment.status == Payment.Status.SUCCESSFUL else None
            return event, receipt, False
        return event, receipt, True
