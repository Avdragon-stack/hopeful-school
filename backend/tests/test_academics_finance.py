from datetime import date
from decimal import Decimal
import pytest
from django.core.exceptions import ValidationError as DjangoValidationError
from apps.academics.models import GradingBand, GradingScale
from apps.academics.services import calculate_result
from apps.finance.models import FeeType, Invoice, Payment, PaymentProviderAttempt, PaymentWebhookEvent, Receipt
from apps.finance.services import (
    PROVIDERS, CanonicalPaymentStatus, InitiationResult, PaymentProvider, ProviderUnavailable, WebhookClaim,
    confirm_payment_from_verified_provider, process_verified_webhook,
)
from apps.students.models import Student

@pytest.mark.django_db
def test_grade_calculation_uses_configured_scale(academic_setup):
    year, _, _ = academic_setup
    scale = GradingScale.objects.create(name="School scale", academic_year=year, is_default=True)
    GradingBand.objects.create(scale=scale, letter="A", minimum=90, maximum=100, is_passing=True)
    GradingBand.objects.create(scale=scale, letter="B", minimum=80, maximum=89.99, is_passing=True)
    result = calculate_result(Decimal("45"), Decimal("50"), scale)
    assert result["percentage"] == Decimal("90.00") and result["letter_grade"] == "A"
    with pytest.raises(DjangoValidationError): calculate_result(Decimal("51"), Decimal("50"), scale)

@pytest.mark.django_db
def test_unconfigured_digital_provider_never_claims_success(academic_setup):
    assert set(PROVIDERS) >= {"telebirr", "cbe_birr", "awash"}
    with pytest.raises(ProviderUnavailable, match="not configured"):
        PROVIDERS["telebirr"].initiate(None, "https://school.example/return")

@pytest.mark.django_db
def test_server_confirmed_payment_updates_balance_and_creates_receipt(user_factory, academic_setup):
    year, _, _ = academic_setup
    cashier = user_factory("cashier@example.com", ["payments.create"], "cashier")
    student = Student.objects.create(student_id="S-2", admission_number="A-2", first_name="Liya", middle_name="M", last_name="B", gender="female", date_of_birth=date(2010,2,1), admission_date=date(2026,9,1))
    invoice = Invoice.objects.create(invoice_number="INV-1", student=student, academic_year=year, issue_date=date(2026,9,1), due_date=date(2026,9,10), subtotal=3000, total=3000, balance=3000, status="issued")
    payment = Payment.objects.create(payment_number="PAY-1", invoice=invoice, amount=1000, method="cash", status="pending", idempotency_key="pay-1", initiated_by=cashier)
    receipt = confirm_payment_from_verified_provider(payment=payment, provider_reference="CASH-001", payload={"source":"cashier"})
    invoice.refresh_from_db(); payment.refresh_from_db()
    assert payment.status == "successful"
    assert invoice.balance == Decimal("2000") and invoice.status == "partial"
    assert receipt.amount == Decimal("1000") and receipt.verification_token


@pytest.mark.django_db
def test_authorized_invoice_creation_calculates_server_totals(client, user_factory, academic_setup):
    year, _, _ = academic_setup
    accountant = user_factory("invoice-accountant@example.com", ["payments.create"], "accountant")
    student = Student.objects.create(
        student_id="S-INVOICE", admission_number="A-INVOICE", first_name="Lensa", middle_name="M",
        last_name="T", gender="female", date_of_birth=date(2010, 2, 1), admission_date=date(2026, 9, 1),
    )
    fee_type = FeeType.objects.create(code="TUITION-TEST", name="Tuition test")
    client.force_authenticate(accountant)
    options = client.get("/api/v1/invoices/creation_options/")
    assert options.status_code == 200
    assert any(row["id"] == student.id for row in options.data["students"])
    response = client.post("/api/v1/invoices/", {
        "student": str(student.id), "academic_year": str(year.id),
        "issue_date": "2026-09-01", "due_date": "2026-09-30", "currency": "etb",
        "line_items": [{
            "fee_type": str(fee_type.id), "description": "September tuition", "quantity": "2.00",
            "unit_amount": "500.00", "discount_amount": "100.00", "penalty_amount": "25.00",
        }],
        "subtotal": "0.01", "total": "0.01", "balance": "0.01", "status": "paid",
    }, format="json")
    assert response.status_code == 201, response.data
    invoice = Invoice.objects.get(pk=response.data["id"])
    assert invoice.invoice_number.startswith("INV-")
    assert invoice.subtotal == Decimal("1000.00") and invoice.discount_total == Decimal("100.00")
    assert invoice.penalty_total == Decimal("25.00") and invoice.total == Decimal("925.00")
    assert invoice.balance == Decimal("925.00") and invoice.status == Invoice.Status.ISSUED
    assert invoice.items.get().line_total == Decimal("925.00")


class FakeInitiationProvider(PaymentProvider):
    name = "telebirr"
    display_name = "Telebirr test adapter"

    @property
    def configured(self): return True

    def initiate(self, payment, return_url, webhook_url=""):
        assert return_url.startswith("http") and webhook_url.endswith("/payments/webhooks/telebirr/")
        return InitiationResult("provider-checkout-001", "https://checkout.example/pay/001", {"accepted": True})


@pytest.mark.django_db
def test_digital_initiation_is_idempotent_and_scoped(monkeypatch, client, user_factory, academic_setup):
    year, _, _ = academic_setup
    payer = user_factory("checkout@example.com", ["payments.initiate"], "student")
    student = Student.objects.create(
        user=payer, student_id="S-CHECKOUT", admission_number="A-CHECKOUT", first_name="Sara",
        middle_name="K", last_name="T", gender="female", date_of_birth=date(2010, 2, 1),
        admission_date=date(2026, 9, 1),
    )
    invoice = Invoice.objects.create(
        invoice_number="INV-CHECKOUT", student=student, academic_year=year,
        issue_date=date(2026, 9, 1), due_date=date(2026, 9, 10), subtotal=2000,
        total=2000, balance=2000, status="issued",
    )
    monkeypatch.setitem(PROVIDERS, "telebirr", FakeInitiationProvider())
    client.force_authenticate(payer)
    request = {
        "invoice": str(invoice.id), "amount": "500.00", "provider": "telebirr",
        "idempotency_key": "checkout-idempotency-001",
    }
    first = client.post("/api/v1/payments/initiate_digital/", request, format="json")
    second = client.post("/api/v1/payments/initiate_digital/", request, format="json")
    assert first.status_code == 201 and second.status_code == 200, (first.data, second.data)
    assert first.data["provider_reference"] == "provider-checkout-001"
    assert second.data["reused"] is True
    assert Payment.objects.filter(idempotency_key=request["idempotency_key"]).count() == 1
    assert PaymentProviderAttempt.objects.count() == 1


@pytest.mark.django_db
def test_in_progress_idempotency_key_never_starts_second_checkout(monkeypatch, client, user_factory, academic_setup):
    year, _, _ = academic_setup
    payer = user_factory("checkout-race@example.com", ["payments.initiate"], "student")
    student = Student.objects.create(
        user=payer, student_id="S-CHECKOUT-RACE", admission_number="A-CHECKOUT-RACE", first_name="Miki",
        middle_name="B", last_name="G", gender="male", date_of_birth=date(2010, 2, 1), admission_date=date(2026, 9, 1),
    )
    invoice = Invoice.objects.create(
        invoice_number="INV-CHECKOUT-RACE", student=student, academic_year=year,
        issue_date=date(2026, 9, 1), due_date=date(2026, 9, 10), subtotal=500,
        total=500, balance=500, status="issued",
    )
    payment = Payment.objects.create(
        payment_number="PAY-CHECKOUT-RACE", invoice=invoice, amount=Decimal("100.00"), currency="ETB",
        method="telebirr", provider="telebirr", status="pending", idempotency_key="checkout-idempotency-race",
        initiated_by=payer,
    )
    PaymentProviderAttempt.objects.create(payment=payment, provider="telebirr", request_fingerprint="0" * 64)
    monkeypatch.setitem(PROVIDERS, "telebirr", FakeInitiationProvider())
    client.force_authenticate(payer)
    response = client.post("/api/v1/payments/initiate_digital/", {
        "invoice": str(invoice.id), "amount": "100.00", "provider": "telebirr",
        "idempotency_key": "checkout-idempotency-race",
    }, format="json")
    assert response.status_code == 409
    assert response.data["code"] == "payment_initiation_in_progress"
    assert PaymentProviderAttempt.objects.count() == 1


class FakeSignedProvider(PaymentProvider):
    name = "telebirr"
    display_name = "Telebirr test adapter"

    @property
    def configured(self): return True

    def verify_webhook(self, raw_body, headers):
        assert headers["x-telebirr-signature"] == "valid-test-signature"
        return WebhookClaim("event-001", "provider-reference-001", "PAY-DIGITAL-1")

    def reconfirm(self, provider_reference):
        return CanonicalPaymentStatus(
            provider_reference=provider_reference, merchant_reference="PAY-DIGITAL-1",
            status="successful", amount=Decimal("1250.00"), currency="ETB",
            response_summary={"verified": True},
        )


@pytest.mark.django_db
def test_signed_webhook_plus_reconfirmation_credits_once(monkeypatch, user_factory, academic_setup):
    year, _, _ = academic_setup
    payer = user_factory("payer@example.com", ["payments.initiate"], "student-payer")
    student = Student.objects.create(
        user=payer, student_id="S-DIGITAL-1", admission_number="A-DIGITAL-1", first_name="Hanna",
        middle_name="M", last_name="B", gender="female", date_of_birth=date(2010, 2, 1),
        admission_date=date(2026, 9, 1),
    )
    invoice = Invoice.objects.create(
        invoice_number="INV-DIGITAL-1", student=student, academic_year=year,
        issue_date=date(2026, 9, 1), due_date=date(2026, 9, 10), subtotal=3000,
        total=3000, balance=3000, status="issued",
    )
    payment = Payment.objects.create(
        payment_number="PAY-DIGITAL-1", invoice=invoice, amount=Decimal("1250.00"),
        method="telebirr", provider="telebirr", status="pending", idempotency_key="digital-idempotency-1",
        initiated_by=payer,
    )
    monkeypatch.setitem(PROVIDERS, "telebirr", FakeSignedProvider())
    raw = b'{"event_id":"event-001"}'
    headers = {"x-telebirr-signature": "valid-test-signature"}
    event, receipt, created = process_verified_webhook(provider_code="telebirr", raw_body=raw, headers=headers)
    assert created is True and event.outcome == "credited" and receipt.payment == payment
    invoice.refresh_from_db(); payment.refresh_from_db()
    assert payment.status == Payment.Status.SUCCESSFUL
    assert invoice.balance == Decimal("1750.00")

    duplicate, duplicate_receipt, duplicate_created = process_verified_webhook(
        provider_code="telebirr", raw_body=raw, headers=headers,
    )
    assert duplicate.pk == event.pk and duplicate_created is False
    assert duplicate_receipt.pk == receipt.pk
    assert PaymentWebhookEvent.objects.count() == 1
    assert Receipt.objects.filter(payment=payment).count() == 1


class FakeWrongMerchantProvider(FakeSignedProvider):
    def verify_webhook(self, raw_body, headers):
        return WebhookClaim("event-wrong-merchant", "provider-reference-merchant", "ATTACKER-REFERENCE")

    def reconfirm(self, provider_reference):
        return CanonicalPaymentStatus(
            provider_reference=provider_reference, merchant_reference="ATTACKER-REFERENCE",
            status="successful", amount=Decimal("700.00"), currency="ETB",
            response_summary={"verified": True},
        )


@pytest.mark.django_db
def test_reconfirmed_merchant_reference_mismatch_never_credits(monkeypatch, user_factory, academic_setup):
    year, _, _ = academic_setup
    payer = user_factory("merchant-mismatch@example.com", [], "student-merchant-mismatch")
    student = Student.objects.create(
        user=payer, student_id="S-MERCHANT-MISMATCH", admission_number="A-MERCHANT-MISMATCH",
        first_name="Ruth", middle_name="A", last_name="K", gender="female",
        date_of_birth=date(2010, 2, 1), admission_date=date(2026, 9, 1),
    )
    invoice = Invoice.objects.create(
        invoice_number="INV-MERCHANT-MISMATCH", student=student, academic_year=year,
        issue_date=date(2026, 9, 1), due_date=date(2026, 9, 10), subtotal=700,
        total=700, balance=700, status="issued",
    )
    payment = Payment.objects.create(
        payment_number="PAY-MERCHANT-MISMATCH", invoice=invoice, amount=Decimal("700.00"),
        method="telebirr", provider="telebirr", provider_reference="provider-reference-merchant",
        status="pending", idempotency_key="merchant-mismatch-idempotency", initiated_by=payer,
    )
    monkeypatch.setitem(PROVIDERS, "telebirr", FakeWrongMerchantProvider())
    event, receipt, created = process_verified_webhook(provider_code="telebirr", raw_body=b"{}", headers={})
    payment.refresh_from_db(); invoice.refresh_from_db()
    assert created is True and receipt is None
    assert event.error_code == "merchant_reference_mismatch"
    assert payment.status == Payment.Status.PENDING and invoice.balance == Decimal("700.00")


class FakeWrongAmountProvider(FakeSignedProvider):
    def verify_webhook(self, raw_body, headers):
        return WebhookClaim("event-wrong-amount", "provider-reference-002", "PAY-DIGITAL-2")

    def reconfirm(self, provider_reference):
        return CanonicalPaymentStatus(
            provider_reference=provider_reference, merchant_reference="PAY-DIGITAL-2",
            status="successful", amount=Decimal("1.00"), currency="ETB",
            response_summary={"verified": True},
        )


@pytest.mark.django_db
def test_reconfirmed_amount_mismatch_never_credits(monkeypatch, user_factory, academic_setup):
    year, _, _ = academic_setup
    payer = user_factory("payer2@example.com", [], "student-payer-2")
    student = Student.objects.create(
        user=payer, student_id="S-DIGITAL-2", admission_number="A-DIGITAL-2", first_name="Dawit",
        middle_name="T", last_name="K", gender="male", date_of_birth=date(2010, 2, 1),
        admission_date=date(2026, 9, 1),
    )
    invoice = Invoice.objects.create(
        invoice_number="INV-DIGITAL-2", student=student, academic_year=year,
        issue_date=date(2026, 9, 1), due_date=date(2026, 9, 10), subtotal=1000,
        total=1000, balance=1000, status="issued",
    )
    payment = Payment.objects.create(
        payment_number="PAY-DIGITAL-2", invoice=invoice, amount=Decimal("1000.00"),
        method="telebirr", provider="telebirr", status="pending", idempotency_key="digital-idempotency-2",
        initiated_by=payer,
    )
    monkeypatch.setitem(PROVIDERS, "telebirr", FakeWrongAmountProvider())
    event, receipt, created = process_verified_webhook(
        provider_code="telebirr", raw_body=b"{}", headers={},
    )
    payment.refresh_from_db(); invoice.refresh_from_db()
    assert created is True and receipt is None
    assert event.outcome == "rejected" and event.error_code == "amount_mismatch"
    assert payment.status == Payment.Status.PENDING and invoice.balance == Decimal("1000.00")
