import re

import pyotp
import pytest
from django.core import mail
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import AccountProfile, Role, RoleRequest, User, UserRole


@pytest.mark.django_db
@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", FRONTEND_URL="https://school.example")
def test_signup_verification_onboarding_and_admin_approval_gate(client, user_factory):
    teacher_role = Role.objects.create(code="teacher", name="Teacher", is_self_requestable=True)
    Role.objects.create(code="admin", name="Administrator", is_protected=True, is_self_requestable=False)
    response = client.post("/api/v1/auth/signup/", {
        "first_name": "Hanna", "last_name": "Bekele", "email": "Hanna@Example.com",
        "password": "A-Strong-Passphrase-2026!", "privacy_accepted": True,
    }, format="json")
    assert response.status_code == 201
    user = User.objects.get(email="hanna@example.com")
    assert user.account_status == User.AccountStatus.PENDING_EMAIL
    assert not UserRole.objects.filter(user=user).exists()  # registration never self-assigns a role
    assert len(mail.outbox) == 1
    raw_token = re.search(r"token=([^\s]+)", mail.outbox[0].body).group(1)

    verified = client.post("/api/v1/auth/email/verify/", {"token": raw_token}, format="json")
    assert verified.status_code == 200
    user.refresh_from_db()
    assert user.email_verified_at and user.account_status == User.AccountStatus.ONBOARDING

    login = client.post("/api/v1/auth/token/", {"email": user.email, "password": "A-Strong-Passphrase-2026!"}, format="json")
    assert login.status_code == 200
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")
    assert client.get("/api/v1/dashboard/summary/").status_code == 403
    profile = client.post("/api/v1/auth/onboarding/profile/", {
        "first_name": "Hanna", "last_name": "Bekele", "phone": "+251911000001",
        "preferred_language": "am", "date_of_birth": "2010-03-04", "gender": "female",
        "address": "Bole, Addis Ababa", "city": "Addis Ababa", "role_code": "teacher",
        "role_reason": "I teach Grade 9.", "privacy_accepted": True,
    }, format="json")
    assert profile.status_code == 200
    request = RoleRequest.objects.get(user=user)
    assert request.role == teacher_role and request.status == "pending"
    assert user.role_links.count() == 0

    admin = user_factory("admin@example.com", ["accounts.approve", "roles.assign"], "admin-role")
    admin.is_superuser = False
    admin.email_verified_at = timezone.now()
    admin.account_status = User.AccountStatus.ACTIVE
    admin.save()
    client.force_authenticate(admin)
    approved = client.post(f"/api/v1/admin/role-requests/{request.id}/approve/", {"reason": "Employment verified"}, format="json")
    assert approved.status_code == 200
    user.refresh_from_db()
    assert user.account_status == User.AccountStatus.APPROVED
    assert UserRole.objects.filter(user=user, role=teacher_role, assigned_by=admin).exists()

    client.force_authenticate(user)
    assert client.get("/api/v1/dashboard/summary/").status_code == 403  # Phase 3 photo remains mandatory


@pytest.mark.django_db
def test_protected_admin_role_cannot_be_requested(client, user_factory):
    Role.objects.create(code="admin", name="Administrator", is_protected=True, is_self_requestable=False)
    user = user_factory("applicant@example.com", [], "empty-role")
    user.email_verified_at = timezone.now()
    user.account_status = User.AccountStatus.ONBOARDING
    user.save()
    client.force_authenticate(user)
    response = client.post("/api/v1/auth/onboarding/profile/", {
        "first_name": "Applicant", "last_name": "One", "phone": "+251911000002",
        "preferred_language": "en", "date_of_birth": "1990-01-01", "gender": "undisclosed",
        "address": "Addis Ababa", "city": "Addis Ababa", "role_code": "admin",
        "privacy_accepted": True,
    }, format="json")
    assert response.status_code == 400
    assert not RoleRequest.objects.filter(user=user).exists()


@pytest.mark.django_db
def test_suspension_revokes_sessions_and_blocks_login(client, user_factory):
    target = user_factory("target@example.com", ["dashboard.view"], "student")
    target.email_verified_at = timezone.now()
    target.set_password("A-Strong-Passphrase-2026!")
    target.save()
    login = client.post("/api/v1/auth/token/", {"email": target.email, "password": "A-Strong-Passphrase-2026!"}, format="json")
    assert login.status_code == 200
    admin = user_factory("admin2@example.com", ["accounts.approve"], "admin-role")
    client.force_authenticate(admin)
    suspended = client.post(f"/api/v1/admin/accounts/{target.id}/suspend/", {"reason": "Security review"}, format="json")
    assert suspended.status_code == 200
    target.refresh_from_db()
    assert target.account_status == User.AccountStatus.SUSPENDED
    client.force_authenticate(None)
    blocked = client.post("/api/v1/auth/token/", {"email": target.email, "password": "A-Strong-Passphrase-2026!"}, format="json")
    assert blocked.status_code == 401
    refreshed = client.post("/api/v1/auth/token/refresh/", {"refresh": login.data["refresh"]}, format="json")
    assert refreshed.status_code == 401


@pytest.mark.django_db
@override_settings(GOOGLE_CLIENT_ID="", GOOGLE_CLIENT_SECRET="")
def test_google_auth_fails_closed_when_not_configured(client):
    response = client.post("/api/v1/auth/google/complete/", {
        "code": "not-a-real-code", "code_verifier": "x" * 43,
        "redirect_uri": "https://school.example/api/auth/google/callback", "nonce": "n" * 24,
    }, format="json")
    assert response.status_code == 401
    assert response.data["code"] == "google_not_configured"


@pytest.mark.django_db
def test_admin_can_enable_and_use_totp(client, user_factory):
    admin = user_factory("secure-admin@example.com", [], "admin")
    admin.set_password("A-Strong-Passphrase-2026!")
    admin.email_verified_at = timezone.now()
    admin.account_status = User.AccountStatus.ACTIVE
    admin.save()
    client.force_authenticate(admin)
    setup = client.post("/api/v1/auth/two-factor/setup/", {}, format="json")
    assert setup.status_code == 200
    code = pyotp.TOTP(setup.data["secret"]).now()
    confirmed = client.post("/api/v1/auth/two-factor/confirm/", {"code": code}, format="json")
    assert confirmed.status_code == 200 and len(confirmed.data["recovery_codes"]) == 8
    recovery_code = confirmed.data["recovery_codes"][0]
    client.force_authenticate(None)
    login = client.post("/api/v1/auth/token/", {"email": admin.email, "password": "A-Strong-Passphrase-2026!"}, format="json")
    assert login.status_code == 200 and login.data["requires_2fa"] is True
    verified = client.post("/api/v1/auth/two-factor/login/", {
        "challenge": login.data["challenge"], "code": pyotp.TOTP(setup.data["secret"]).now(),
    }, format="json")
    assert verified.status_code == 200 and verified.data["access"]

    recovery_login = client.post("/api/v1/auth/token/", {"email": admin.email, "password": "A-Strong-Passphrase-2026!"}, format="json")
    recovered = client.post("/api/v1/auth/two-factor/login/", {
        "challenge": recovery_login.data["challenge"], "code": recovery_code,
    }, format="json")
    assert recovered.status_code == 200 and recovered.data["access"]
    replay_login = client.post("/api/v1/auth/token/", {"email": admin.email, "password": "A-Strong-Passphrase-2026!"}, format="json")
    replay = client.post("/api/v1/auth/two-factor/login/", {
        "challenge": replay_login.data["challenge"], "code": recovery_code,
    }, format="json")
    assert replay.status_code == 401


@pytest.mark.django_db
def test_tracked_session_rotation_and_immediate_logout_all(client, user_factory):
    user = user_factory("sessions@example.com", ["dashboard.view"], "student")
    user.set_password("A-Strong-Passphrase-2026!")
    user.email_verified_at = timezone.now()
    user.account_status = User.AccountStatus.ACTIVE
    user.save()

    login = client.post("/api/v1/auth/token/", {
        "email": user.email, "password": "A-Strong-Passphrase-2026!",
    }, format="json")
    assert login.status_code == 200

    refreshed = client.post("/api/v1/auth/token/refresh/", {"refresh": login.data["refresh"]}, format="json")
    assert refreshed.status_code == 200
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {refreshed.data['access']}")
    assert client.get("/api/v1/auth/me/").status_code == 200

    logged_out = client.post("/api/v1/auth/logout-all/", {}, format="json")
    assert logged_out.status_code == 200
    assert client.get("/api/v1/auth/me/").status_code == 401
    assert client.post("/api/v1/auth/token/refresh/", {"refresh": refreshed.data["refresh"]}, format="json").status_code == 401


@pytest.mark.django_db
def test_single_logout_immediately_revokes_access_token(client, user_factory):
    user = user_factory("single-session@example.com", ["dashboard.view"], "student-single")
    user.set_password("A-Strong-Passphrase-2026!")
    user.email_verified_at = timezone.now()
    user.account_status = User.AccountStatus.ACTIVE
    user.save()
    login = client.post("/api/v1/auth/token/", {
        "email": user.email, "password": "A-Strong-Passphrase-2026!",
    }, format="json")
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")
    assert client.post("/api/v1/auth/logout/", {"refresh": login.data["refresh"]}, format="json").status_code == 204
    assert client.get("/api/v1/auth/me/").status_code == 401
