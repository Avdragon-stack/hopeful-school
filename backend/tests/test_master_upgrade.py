import hashlib
import io
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from unittest.mock import patch

import pytest
from PIL import Image
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import transaction
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.core.encryption import encrypt_bytes
from apps.core.models import SystemConfiguration, SystemModule
from apps.identity.models import CaptureSession, DigitalID, IDCardHistory, ProtectedPhoto
from apps.identity.services import issue_digital_id
from apps.students.admission_services import reserve_student_id
from apps.students.models import (
    AdmissionApplication, AdmissionConfiguration, AdmissionDocumentRequirement, AdmissionGradeOption,
    Enrollment, Student, StudentIDCounter, StudentIDHistory,
)


@pytest.mark.django_db
@override_settings(DEBUG=False)
def test_demo_seed_is_blocked_outside_debug_mode():
    with pytest.raises(CommandError, match="disabled outside DEBUG"):
        call_command("seed_demo")


@pytest.mark.django_db
@override_settings(DEBUG=True)
def test_demo_seed_requires_explicit_strong_password():
    with patch.dict("os.environ", {"DEMO_PASSWORD": ""}, clear=False):
        with pytest.raises(CommandError, match="at least 14 characters"):
            call_command("seed_demo")


@pytest.mark.django_db
def test_owner_module_lock_cannot_be_bypassed_by_system_admin(client, user_factory):
    owner = user_factory("owner-control@example.com", ["modules.manage", "students.view"], "school-owner")
    admin = user_factory("admin-control@example.com", ["modules.manage", "students.view"], "admin")
    teacher = user_factory("teacher-control@example.com", ["students.view"], "teacher")
    module = SystemModule.objects.get(code="student_management")

    client.force_authenticate(owner)
    locked = client.post(f"/api/v1/system/modules/{module.id}/set_state/", {"state": "locked"}, format="json")
    assert locked.status_code == 200 and locked.data["state"] == "locked"

    client.force_authenticate(teacher)
    denied = client.get("/api/v1/students/")
    assert denied.status_code == 403 and denied.data["code"] == "module_locked"

    client.force_authenticate(admin)
    bypass = client.post(f"/api/v1/system/modules/{module.id}/set_state/", {"state": "active"}, format="json")
    assert bypass.status_code == 403

    client.force_authenticate(owner)
    assert client.get("/api/v1/students/").status_code == 200
    unlocked = client.post(f"/api/v1/system/modules/{module.id}/set_state/", {"state": "active"}, format="json")
    assert unlocked.status_code == 200


@pytest.mark.django_db
def test_global_maintenance_allows_owner_control_but_blocks_ordinary_modules(client, user_factory):
    owner = user_factory("owner-maintenance@example.com", ["modules.manage", "students.view"], "school-owner")
    teacher = user_factory("teacher-maintenance@example.com", ["students.view"], "teacher")
    configuration = SystemConfiguration.objects.get()
    client.force_authenticate(owner)
    response = client.patch(f"/api/v1/system/configuration/{configuration.id}/", {"maintenance_mode": True}, format="json")
    assert response.status_code == 200
    client.force_authenticate(teacher)
    assert client.get("/api/v1/students/").status_code == 503
    client.force_authenticate(owner)
    assert client.get("/api/v1/students/").status_code == 200


@pytest.mark.django_db
@override_settings(REQUIRE_PRIVILEGED_MFA=True)
def test_privileged_role_requires_mfa_for_operational_access(client, user_factory):
    principal = user_factory("principal-mfa@example.com", ["students.view"], "principal")
    role = principal.role_links.get().role
    role.authority_level = 3
    role.save(update_fields=["authority_level"])
    client.force_authenticate(principal)
    denied = client.get("/api/v1/students/")
    assert denied.status_code == 403 and denied.data["code"] == "mfa_enrollment_required"
    principal.two_factor_enabled = True
    principal.save(update_fields=["two_factor_enabled"])
    assert client.get("/api/v1/students/").status_code == 200


@pytest.mark.django_db
def test_student_id_annual_sequences_and_rollback():
    with pytest.raises(RuntimeError):
        with transaction.atomic():
            assert reserve_student_id(2026) == ("HGA-0001-26", 1)
            raise RuntimeError("force rollback")
    assert not StudentIDCounter.objects.filter(year=2026).exists()
    assert reserve_student_id(2026) == ("HGA-0001-26", 1)
    assert reserve_student_id(2026) == ("HGA-0002-26", 2)
    assert reserve_student_id(2027) == ("HGA-0001-27", 1)
    assert reserve_student_id(2025) == ("HGA-0001-25", 1)


@pytest.mark.django_db(transaction=True)
def test_student_id_reservation_is_unique_under_sqlite_threads():
    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(executor.map(lambda _: reserve_student_id(2030), range(24)))
    identifiers = {identifier for identifier, _ in results}
    sequences = sorted(sequence for _, sequence in results)
    assert len(identifiers) == 24
    assert sequences == list(range(1, 25))
    assert StudentIDCounter.objects.get(year=2030).last_number == 24


@pytest.mark.django_db
@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    FRONTEND_URL="https://school.example",
)
def test_public_admission_review_enrollment_id_and_activation(client, user_factory, academic_setup):
    year, grade, classroom = academic_setup
    Role.objects.get_or_create(code="student", defaults={"name": "Student", "authority_level": 4})
    configuration = AdmissionConfiguration.objects.get()
    configuration.is_open = True
    configuration.required_fields = []
    configuration.save(update_fields=["is_open", "required_fields", "updated_at"])
    AdmissionGradeOption.objects.create(
        configuration=configuration, academic_year=year, grade=grade,
        available_streams=["general"], is_enabled=True,
    )
    AdmissionDocumentRequirement.objects.filter(configuration=configuration).update(required=False)
    requirement, _ = AdmissionDocumentRequirement.objects.update_or_create(
        configuration=configuration, code="identity_document",
        defaults={
            "title_en": "Identity document", "title_am": "የመታወቂያ ሰነድ",
            "required": True, "allowed_extensions": ["pdf"], "order": 1,
        },
    )

    public = APIClient()
    created = public.post("/api/v1/public/admissions/applications/", {
        "academic_year": str(year.id), "applying_grade": str(grade.id),
        "first_name": "Marta", "middle_name": "Abel", "last_name": "Kebede",
        "gender": "female", "date_of_birth": "2011-04-02", "contact_number": "+251911222333",
        "email": "marta.applicant@example.com", "residential_address": "Addis Ababa",
        "guardian_name": "Abel Kebede", "guardian_relationship": "father",
        "guardian_phone": "+251911222444", "guardian_address": "Addis Ababa",
        "previous_school": "Previous School", "previous_grade": "Grade 8", "requested_stream": "general",
    }, format="json")
    assert created.status_code == 201, created.data
    reference, token = created.data["application_number"], created.data["tracking_token"]
    assert reference.startswith("HGA-APP-") and len(token) >= 30

    uploaded = public.post(
        f"/api/v1/public/admissions/applications/{reference}/documents/",
        {
            "token": token, "document_type": requirement.code,
            "file": SimpleUploadedFile("identity.pdf", b"%PDF-1.7\napplication document", content_type="application/pdf"),
        },
        format="multipart",
    )
    assert uploaded.status_code == 201, uploaded.data
    submitted = public.post(
        f"/api/v1/public/admissions/applications/{reference}/submit/",
        {"application_number": reference, "token": token}, format="json",
    )
    assert submitted.status_code == 200, submitted.data
    assert submitted.data["status"] == "submitted"
    tracked = public.post(
        "/api/v1/public/admissions/track/",
        {"application_number": reference, "token": token}, format="json",
    )
    assert tracked.status_code == 200 and tracked.data["status"] == "submitted"

    registrar = user_factory(
        "registrar-admission@example.com",
        ["admissions.view", "admissions.update", "admissions.enroll"],
        "registrar",
    )
    client.force_authenticate(registrar)
    application = AdmissionApplication.objects.get(application_number=reference)
    assert client.post(f"/api/v1/applications/{application.id}/start_review/", {}, format="json").status_code == 200
    assert client.post(f"/api/v1/applications/{application.id}/approve/", {}, format="json").status_code == 200
    enrolled = client.post(f"/api/v1/applications/{application.id}/confirm_enrollment/", {
        "classroom": str(classroom.id), "enrollment_date": "2026-09-15", "stream": "general",
    }, format="json")
    assert enrolled.status_code == 201, enrolled.data
    student = Student.objects.get(application=application)
    assert student.student_id == "HGA-0001-26"
    assert StudentIDHistory.objects.get(student=student).generated_student_id == student.student_id
    assert student.user.account_status == User.AccountStatus.PENDING_EMAIL
    assert enrolled.data["activation_delivery"] == "sent"

    initial_token_match = re.search(r"student-activation\?token=([^\s]+)", mail.outbox[-1].body)
    assert initial_token_match
    reissued = client.post(f"/api/v1/applications/{application.id}/resend_activation/", {}, format="json")
    assert reissued.status_code == 200 and reissued.data["activation_delivery"] == "sent"
    token_match = re.search(r"student-activation\?token=([^\s]+)", mail.outbox[-1].body)
    assert token_match and token_match.group(1) != initial_token_match.group(1)
    assert public.post("/api/v1/public/student-accounts/activate/", {
        "token": initial_token_match.group(1), "password": "A-Strong-Student-Passphrase-2026!",
    }, format="json").status_code == 400
    activated = public.post("/api/v1/public/student-accounts/activate/", {
        "token": token_match.group(1), "password": "A-Strong-Student-Passphrase-2026!",
    }, format="json")
    assert activated.status_code == 200
    student.refresh_from_db(); student.user.refresh_from_db()
    assert student.account_status == Student.AccountStatus.PHOTO_REQUIRED
    assert student.user.account_status == User.AccountStatus.APPROVED
    assert public.post("/api/v1/public/student-accounts/activate/", {
        "token": token_match.group(1), "password": "Another-Strong-Passphrase-2026!",
    }, format="json").status_code == 400


@pytest.mark.django_db
def test_role_hierarchy_prevents_self_assignment_and_admin_owner_escalation(client, user_factory):
    owner_role, _ = Role.objects.get_or_create(code="school-owner", defaults={"name": "School Owner", "authority_level": 1})
    owner_role.authority_level = 1; owner_role.save(update_fields=["authority_level"])
    admin = user_factory("hierarchy-admin@example.com", ["roles.assign", "accounts.approve"], "admin")
    target = user_factory("hierarchy-target@example.com", [], "teacher")
    client.force_authenticate(admin)
    self_assign = client.post(f"/api/v1/admin/accounts/{admin.id}/assign_role/", {"role_code": "teacher"}, format="json")
    assert self_assign.status_code == 403
    escalation = client.post(f"/api/v1/admin/accounts/{target.id}/assign_role/", {"role_code": "school-owner"}, format="json")
    assert escalation.status_code == 403


@pytest.mark.django_db
def test_student_card_pdf_and_lost_card_replacement_history(client, user_factory, academic_setup):
    year, _, classroom = academic_setup
    student_user = user_factory("card-student@example.com", ["idcards.view_self"], "student")
    issuer = user_factory("card-issuer@example.com", ["idcards.issue"], "registrar")
    student = Student.objects.create(
        user=student_user, student_id="HGA-0001-26", admission_number="APP-CARD-1",
        first_name="Selam", middle_name="Marta", last_name="Kebede", gender="female",
        date_of_birth=date(2011, 5, 2), admission_date=date(2026, 9, 1), enrollment_year=2026,
        account_status=Student.AccountStatus.ACTIVE,
    )
    Enrollment.objects.create(
        student=student, academic_year=year, classroom=classroom,
        enrollment_date=date(2026, 9, 1), stream="general", status=Enrollment.Status.ACTIVE,
        decided_by=issuer, decision_at=timezone.now(),
    )
    image = Image.new("RGB", (360, 480), (210, 225, 215))
    image_buffer = io.BytesIO(); image.save(image_buffer, format="JPEG")
    image_bytes = image_buffer.getvalue()
    session = CaptureSession.objects.create(
        user=student_user, token_hash=hashlib.sha256(b"card-session").hexdigest(),
        challenge=[], status=CaptureSession.Status.SUBMITTED,
        expires_at=timezone.now() + timezone.timedelta(minutes=10),
    )
    photo = ProtectedPhoto.objects.create(
        user=student_user, capture_session=session, encrypted_blob=encrypt_bytes(image_bytes),
        mime_type="image/jpeg", byte_size=len(image_bytes), checksum_sha256=hashlib.sha256(image_bytes).hexdigest(),
        width=360, height=480, status=ProtectedPhoto.Status.APPROVED, approved_at=timezone.now(),
    )
    card = issue_digital_id(student_user, photo, issuer)
    client.force_authenticate(student_user)
    pdf = client.get(f"/api/v1/identity/cards/{card.id}/pdf/")
    assert pdf.status_code == 200
    assert pdf["Content-Type"] == "application/pdf"
    assert bytes(pdf.content).startswith(b"%PDF")
    card.refresh_from_db()
    assert card.print_count == 1
    assert IDCardHistory.objects.filter(card=card, action=IDCardHistory.Action.PRINTED).exists()

    client.force_authenticate(issuer)
    replacement = client.post(
        f"/api/v1/identity/cards/{card.id}/replace/",
        {"reason": "Student reported the physical card lost."}, format="json",
    )
    assert replacement.status_code == 201, replacement.data
    card.refresh_from_db()
    new_card = DigitalID.objects.get(pk=replacement.data["id"])
    assert card.status == DigitalID.Status.REPLACED
    assert new_card.replacement_of == card
    assert new_card.status == DigitalID.Status.ACTIVE
    assert IDCardHistory.objects.filter(card=card, action=IDCardHistory.Action.REPLACED).exists()
