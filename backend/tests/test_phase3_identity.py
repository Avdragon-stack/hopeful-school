import base64
import io
from datetime import date

import pytest
from PIL import Image
from django.test import override_settings
from django.utils import timezone

from apps.accounts.models import AccessPermission, AccountProfile, RolePermission, User
from apps.core.encryption import decrypt_bytes
from apps.identity.models import CaptureSession, ConsentDocument, DigitalID, GuardianConsent, LivenessCheck, ProtectedPhoto
from apps.identity.services import digital_id_token
from apps.students.models import Guardian, Student, StudentGuardian


def camera_data_url():
    image = Image.effect_noise((640, 640), 100).convert("RGB")
    output = io.BytesIO()
    image.save(output, format="JPEG", quality=90)
    return "data:image/jpeg;base64," + base64.b64encode(output.getvalue()).decode(), output.getvalue()


def approved_user(user_factory, email="approved@example.com", role="student", dob=date(1990, 1, 1)):
    user = user_factory(email, ["photos.capture_self", "idcards.view_self"], role)
    user.account_status = User.AccountStatus.APPROVED
    user.email_verified_at = timezone.now()
    user.save()
    AccountProfile.objects.create(
        user=user, date_of_birth=dob, gender="undisclosed", address="Addis Ababa",
        city="Addis Ababa", privacy_notice_version="hga-privacy-v1",
        privacy_accepted_at=timezone.now(), completed_at=timezone.now(),
    )
    return user


@pytest.mark.django_db
@override_settings(LIVENESS_PROVIDER="unconfigured", ALLOW_DEVELOPMENT_LIVENESS=False)
def test_capture_fails_closed_without_liveness_provider(client, user_factory):
    user = approved_user(user_factory)
    client.force_authenticate(user)
    response = client.post("/api/v1/identity/capture-sessions/", {}, format="json")
    assert response.status_code == 503
    assert response.data["code"] == "liveness_unavailable"


@pytest.mark.django_db
@override_settings(
    LIVENESS_PROVIDER="development", ALLOW_DEVELOPMENT_LIVENESS=True,
    REQUIRE_PRODUCTION_LIVENESS=False, REQUIRE_APPROVED_PHOTO_FOR_PORTAL=True, DEBUG=True,
)
def test_live_capture_review_id_and_gate_revocation(client, user_factory):
    user = approved_user(user_factory, "photo-user@example.com")
    dashboard_permission, _ = AccessPermission.objects.get_or_create(code="dashboard.view", defaults={"name": "Dashboard view", "module": "dashboard"})
    gate_permission, _ = AccessPermission.objects.get_or_create(code="idcards.verify_gate", defaults={"name": "Gate verification", "module": "idcards"})
    RolePermission.objects.get_or_create(role=user.role_links.first().role, permission=dashboard_permission)
    RolePermission.objects.get_or_create(role=user.role_links.first().role, permission=gate_permission)
    client.force_authenticate(user)
    assert client.get("/api/v1/dashboard/summary/").status_code == 403
    started = client.post("/api/v1/identity/capture-sessions/", {}, format="json")
    assert started.status_code == 201
    assert started.data["liveness_provider"]["development_mode"] is True

    data_url, raw = camera_data_url()
    submitted = client.post("/api/v1/identity/captures/submit/", {
        "token": started.data["token"], "image": data_url,
        "challenge_evidence": {"completed": started.data["challenge"]},
    }, format="json")
    assert submitted.status_code == 201
    photo = ProtectedPhoto.objects.get(pk=submitted.data["id"])
    assert photo.status == ProtectedPhoto.Status.PENDING_REVIEW
    assert bytes(photo.encrypted_blob) != raw
    assert decrypt_bytes(photo.encrypted_blob) == raw
    assert photo.capture_session.liveness_check.production_grade is False

    replay = client.post("/api/v1/identity/captures/submit/", {
        "token": started.data["token"], "image": data_url,
        "challenge_evidence": {"completed": started.data["challenge"]},
    }, format="json")
    assert replay.status_code == 400

    admin = user_factory("photo-admin@example.com", ["photos.review", "idcards.issue", "idcards.revoke"], "photo-admin")
    client.force_authenticate(admin)
    approved = client.post(f"/api/v1/identity/photo-reviews/{photo.id}/review/", {
        "decision": "approved", "reason": "Image and evidence reviewed",
    }, format="json")
    assert approved.status_code == 200
    user.refresh_from_db()
    photo.refresh_from_db()
    assert user.account_status == User.AccountStatus.ACTIVE
    assert photo.status == ProtectedPhoto.Status.APPROVED
    card = DigitalID.objects.get(user=user, status=DigitalID.Status.ACTIVE)
    client.force_authenticate(user)
    assert client.get("/api/v1/dashboard/summary/").status_code == 200

    scanner = user_factory("gate@example.com", ["idcards.verify_gate"], "security-staff")
    scanner_capture = CaptureSession.objects.create(
        user=scanner, token_hash="a" * 64, challenge=["look_forward"], status=CaptureSession.Status.SUBMITTED,
        expires_at=timezone.now() + timezone.timedelta(minutes=10), consumed_at=timezone.now(),
    )
    LivenessCheck.objects.create(
        capture_session=scanner_capture, provider="test-certified", provider_reference="scanner-certified",
        result=LivenessCheck.Result.PASSED, production_grade=True,
    )
    ProtectedPhoto.objects.create(
        user=scanner, capture_session=scanner_capture, encrypted_blob=photo.encrypted_blob,
        mime_type=photo.mime_type, byte_size=photo.byte_size, checksum_sha256=photo.checksum_sha256,
        width=photo.width, height=photo.height, status=ProtectedPhoto.Status.APPROVED,
        quality_results=photo.quality_results, approved_at=timezone.now(), expires_at=timezone.now()+timezone.timedelta(days=365),
    )
    client.force_authenticate(scanner)
    verified = client.post("/api/v1/identity/gate/verify/", {
        "token": f"HGA-ID:{digital_id_token(card)}", "gate": "Main gate",
    }, format="json")
    assert verified.status_code == 200 and verified.data["valid"] is True
    assert "photo_url" in verified.data
    photo_content = client.get(verified.data["photo_url"].replace("/api/backend/", "/api/v1/"))
    assert photo_content.status_code == 200 and photo_content.content == raw
    assert photo_content["Cache-Control"].startswith("private, no-store")

    user.account_status = User.AccountStatus.SUSPENDED
    user.save(update_fields=["account_status"])
    invalid = client.post("/api/v1/identity/gate/verify/", {"token": digital_id_token(card)}, format="json")
    assert invalid.status_code == 200 and invalid.data == {"valid": False, "reason": "Account is not active"}


@pytest.mark.django_db
@override_settings(
    LIVENESS_PROVIDER="development", ALLOW_DEVELOPMENT_LIVENESS=True,
    REQUIRE_PRODUCTION_LIVENESS=False, DEBUG=True,
)
def test_minor_capture_requires_verified_linked_guardian_consent(client, user_factory):
    minor = approved_user(user_factory, "minor@example.com", "student", date(2012, 4, 10))
    guardian_user = user_factory("guardian@example.com", ["consents.record_linked"], "parent-guardian")
    student = Student.objects.create(
        user=minor, student_id="HGA-MINOR-1", admission_number="ADM-MINOR-1",
        first_name="Minor", middle_name="Test", last_name="Student", gender="undisclosed",
        date_of_birth=date(2012, 4, 10), admission_date=date(2026, 9, 1),
    )
    guardian = Guardian.objects.create(
        user=guardian_user, first_name="Linked", last_name="Guardian", phone="+251911000010",
    )
    StudentGuardian.objects.create(student=student, guardian=guardian, relationship="guardian", is_primary=True)

    client.force_authenticate(minor)
    blocked = client.post("/api/v1/identity/capture-sessions/", {}, format="json")
    assert blocked.status_code == 403

    document = ConsentDocument.objects.filter(language="en", is_active=True).first()
    client.force_authenticate(guardian_user)
    consent = client.post("/api/v1/identity/guardian-consents/", {
        "subject_id": minor.pk, "document_id": str(document.id), "decision": "granted",
        "attestation": True, "reason": "I am the linked legal guardian",
    }, format="json")
    assert consent.status_code == 201
    assert GuardianConsent.objects.get(pk=consent.data["id"]).document_text_hash == document.text_hash

    client.force_authenticate(minor)
    allowed = client.post("/api/v1/identity/capture-sessions/", {}, format="json")
    assert allowed.status_code == 201


@pytest.mark.django_db
@override_settings(
    LIVENESS_PROVIDER="development", ALLOW_DEVELOPMENT_LIVENESS=True,
    REQUIRE_PRODUCTION_LIVENESS=True, DEBUG=True,
)
def test_development_liveness_cannot_be_approved_when_production_evidence_required(client, user_factory):
    user = approved_user(user_factory, "production-required@example.com", "student")
    client.force_authenticate(user)
    started = client.post("/api/v1/identity/capture-sessions/", {}, format="json")
    data_url, _ = camera_data_url()
    submitted = client.post("/api/v1/identity/captures/submit/", {
        "token": started.data["token"], "image": data_url,
        "challenge_evidence": {"completed": started.data["challenge"]},
    }, format="json")
    admin = user_factory("strict-admin@example.com", ["photos.review"], "strict-photo-admin")
    client.force_authenticate(admin)
    review = client.post(f"/api/v1/identity/photo-reviews/{submitted.data['id']}/review/", {
        "decision": "approved", "reason": "Attempt",
    }, format="json")
    assert review.status_code == 400
    user.refresh_from_db()
    assert user.account_status == User.AccountStatus.APPROVED
