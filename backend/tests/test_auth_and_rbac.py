import pytest
from django.test import override_settings
from django.utils import timezone
from apps.accounts.models import LoginHistory, User
from apps.communications.models import Notification

@pytest.mark.django_db
def test_login_returns_real_jwt_and_history(client):
    User.objects.create_user(username="admin", email="admin@example.com", password="StrongPass!2026")
    response = client.post("/api/v1/auth/token/", {"email":"admin@example.com", "password":"StrongPass!2026"}, format="json")
    assert response.status_code == 200
    assert response.data["access"] and response.data["refresh"]
    assert response.data["user"]["email"] == "admin@example.com"
    assert LoginHistory.objects.filter(successful=True).exists()

@pytest.mark.django_db
def test_repeated_bad_logins_lock_account(client):
    user = User.objects.create_user(username="locked", email="locked@example.com", password="StrongPass!2026")
    for _ in range(5):
        response = client.post("/api/v1/auth/token/", {"email":user.email, "password":"wrong-password"}, format="json")
        assert response.status_code == 401
    user.refresh_from_db()
    assert user.locked_until > timezone.now()
    correct = client.post("/api/v1/auth/token/", {"email":user.email, "password":"StrongPass!2026"}, format="json")
    assert correct.status_code == 401
    assert correct.data["code"] == "account_locked"

@pytest.mark.django_db
def test_teacher_cannot_access_financial_records(client, user_factory):
    teacher = user_factory("teacher@example.com", ["students.view", "attendance.manage"], "teacher")
    client.force_authenticate(teacher)
    assert client.get("/api/v1/payments/").status_code == 403
    assert client.get("/api/v1/invoices/").status_code == 403

@pytest.mark.django_db
def test_parent_finance_queryset_is_limited_to_linked_children(client, user_factory, academic_setup):
    from datetime import date
    from apps.finance.models import Invoice
    from apps.students.models import Guardian, Student, StudentGuardian
    year, _, _ = academic_setup
    parent_user = user_factory("parent@example.com", ["payments.view", "dashboard.view"], "parent-guardian")
    guardian = Guardian.objects.create(user=parent_user, first_name="Mulu", last_name="Bekele", phone="+251900000001")
    own = Student.objects.create(student_id="OWN-1", admission_number="OWN-A", first_name="Hanna", middle_name="M", last_name="B", gender="female", date_of_birth=date(2010,1,1), admission_date=date(2026,9,1))
    other = Student.objects.create(student_id="OTHER-1", admission_number="OTHER-A", first_name="Liya", middle_name="M", last_name="T", gender="female", date_of_birth=date(2010,2,1), admission_date=date(2026,9,1))
    StudentGuardian.objects.create(student=own, guardian=guardian, relationship="mother", is_primary=True)
    Invoice.objects.create(invoice_number="OWN-INV", student=own, academic_year=year, issue_date=date(2026,9,1), due_date=date(2026,9,10), total=100, balance=100, status="issued")
    Invoice.objects.create(invoice_number="OTHER-INV", student=other, academic_year=year, issue_date=date(2026,9,1), due_date=date(2026,9,10), total=100, balance=100, status="issued")
    client.force_authenticate(parent_user)
    response = client.get("/api/v1/invoices/")
    assert response.status_code == 200
    assert [row["invoice_number"] for row in response.data["results"]] == ["OWN-INV"]
    dashboard = client.get("/api/v1/dashboard/summary/")
    assert dashboard.status_code == 200
    assert dashboard.data["metrics"]["total_students"] == 1
    assert dashboard.data["metrics"]["outstanding_tuition"] == 100
    assert dashboard.data["recent_activity"] == []


@pytest.mark.django_db
def test_users_cannot_create_notifications_through_read_api(client, user_factory):
    user = user_factory("notifications@example.com", ["notifications.view"], "student-notifications")
    client.force_authenticate(user)
    response = client.post("/api/v1/notifications/", {
        "recipient": user.pk, "notification_type": "forged", "title": "Forged", "message": "Forged",
    }, format="json")
    assert response.status_code == 405


@pytest.mark.django_db
def test_notification_control_is_scoped_and_supports_read_actions(client, user_factory):
    user = user_factory("notification-owner@example.com", ["notifications.view"], "notification-owner")
    other = user_factory("notification-other@example.com", ["notifications.view"], "notification-other")
    first = Notification.objects.create(
        recipient=user, notification_type="account", title="Account ready",
        message="Your account is ready.", action_url="/dashboard",
    )
    second = Notification.objects.create(
        recipient=user, notification_type="security", title="Security notice", message="Review your sessions.",
    )
    hidden = Notification.objects.create(
        recipient=other, notification_type="private", title="Other user", message="Must remain private.",
    )
    client.force_authenticate(user)

    listing = client.get("/api/v1/notifications/")
    assert listing.status_code == 200 and listing.data["count"] == 2
    assert {row["id"] for row in listing.data["results"]} == {str(first.id), str(second.id)}
    assert "recipient" not in listing.data["results"][0]
    assert client.get("/api/v1/notifications/unread-count/").data == {"count": 2}
    assert client.get(f"/api/v1/notifications/{hidden.id}/").status_code == 404

    marked = client.post(f"/api/v1/notifications/{first.id}/mark-read/", {}, format="json")
    assert marked.status_code == 200 and marked.data["status"] == "read" and marked.data["read_at"]
    assert client.get("/api/v1/notifications/unread-count/").data == {"count": 1}
    all_marked = client.post("/api/v1/notifications/mark-all-read/", {}, format="json")
    assert all_marked.status_code == 200 and all_marked.data == {"updated": 1, "unread_count": 0}
    assert Notification.objects.filter(recipient=user, status=Notification.Status.READ).count() == 2
    hidden.refresh_from_db()
    assert hidden.status == Notification.Status.QUEUED


@pytest.mark.django_db
def test_global_search_requires_domain_permission_and_returns_working_links(client, user_factory):
    from datetime import date
    from apps.students.models import Student

    student = Student.objects.create(
        student_id="HGA-SEARCH-26", admission_number="SEARCH-A", first_name="Searchable",
        middle_name="M", last_name="Student", gender="female", date_of_birth=date(2010, 1, 1),
        admission_date=date(2026, 9, 1),
    )
    reports_only = user_factory("reports-search@example.com", ["search.use", "reports.view"], "reports-search")
    client.force_authenticate(reports_only)
    denied_domain = client.get("/api/v1/search/?q=Searchable")
    assert denied_domain.status_code == 200 and denied_domain.data["results"] == []

    registrar = user_factory("registrar-search@example.com", ["search.use", "students.view"], "registrar")
    client.force_authenticate(registrar)
    found = client.get("/api/v1/search/?q=Searchable")
    assert found.status_code == 200 and len(found.data["results"]) == 1
    result = found.data["results"][0]
    assert result["id"] == str(student.id)
    assert result["url"] == "/students?search=HGA-SEARCH-26"


@pytest.mark.django_db
@override_settings(REQUIRE_PRIVILEGED_MFA=True)
def test_global_search_does_not_bypass_privileged_mfa(client, user_factory):
    from datetime import date
    from apps.students.models import Student

    Student.objects.create(
        student_id="HGA-MFA-SEARCH", admission_number="MFA-SEARCH", first_name="Protected",
        middle_name="M", last_name="Student", gender="female", date_of_birth=date(2010, 1, 1),
        admission_date=date(2026, 9, 1),
    )
    principal = user_factory("principal-search@example.com", ["search.use", "students.view"], "principal")
    role = principal.role_links.get().role
    role.authority_level = 3
    role.save(update_fields=["authority_level"])
    client.force_authenticate(principal)
    assert client.get("/api/v1/search/?q=Protected").data["results"] == []
    principal.two_factor_enabled = True
    principal.save(update_fields=["two_factor_enabled"])
    assert len(client.get("/api/v1/search/?q=Protected").data["results"]) == 1


@pytest.mark.django_db
def test_student_results_are_limited_to_own_approved_records(client, user_factory, academic_setup):
    from datetime import date
    from apps.academics.models import Exam, ExamResult, Subject
    from apps.students.models import Enrollment, Student

    year, _, classroom = academic_setup
    own_user = user_factory("own-results@example.com", ["grades.view"], "student")
    peer_user = user_factory("peer-results@example.com", ["grades.view"], "student")
    own_student = Student.objects.create(
        user=own_user, student_id="RESULT-OWN", admission_number="RESULT-A-OWN", first_name="Hana",
        middle_name="M", last_name="B", gender="female", date_of_birth=date(2010, 1, 1), admission_date=date(2026, 9, 1),
    )
    peer_student = Student.objects.create(
        user=peer_user, student_id="RESULT-PEER", admission_number="RESULT-A-PEER", first_name="Liya",
        middle_name="T", last_name="K", gender="female", date_of_birth=date(2010, 1, 1), admission_date=date(2026, 9, 1),
    )
    own_enrollment = Enrollment.objects.create(student=own_student, academic_year=year, classroom=classroom, enrollment_date=date(2026, 9, 1), status="active")
    peer_enrollment = Enrollment.objects.create(student=peer_student, academic_year=year, classroom=classroom, enrollment_date=date(2026, 9, 1), status="active")
    subject = Subject.objects.create(code="MATH-SCOPE", name="Mathematics scope test")
    exam = Exam.objects.create(
        academic_year=year, classroom=classroom, subject=subject, exam_type="quiz", title="Scoped quiz",
        exam_date=date(2026, 10, 1), duration_minutes=45, maximum_mark=100, weight_percent=10, is_published=True,
    )
    ExamResult.objects.create(exam=exam, enrollment=own_enrollment, mark=90, percentage=90, letter_grade="A", is_passing=True, approved_at=timezone.now())
    ExamResult.objects.create(exam=exam, enrollment=peer_enrollment, mark=70, percentage=70, letter_grade="C", is_passing=True, approved_at=timezone.now())
    ExamResult.objects.create(
        exam=Exam.objects.create(
            academic_year=year, classroom=classroom, subject=subject, exam_type="quiz", title="Unapproved quiz",
            exam_date=date(2026, 10, 2), duration_minutes=45, maximum_mark=100, weight_percent=10, is_published=True,
        ),
        enrollment=own_enrollment, mark=80, percentage=80, letter_grade="B", is_passing=True,
    )
    client.force_authenticate(own_user)
    response = client.get("/api/v1/results/")
    assert response.status_code == 200
    assert len(response.data["results"]) == 1
    assert response.data["results"][0]["student_name"] == own_student.full_name


@pytest.mark.django_db
def test_student_documents_use_private_scoped_delivery(client, user_factory, tmp_path, settings):
    from datetime import date
    from django.core.files.uploadedfile import SimpleUploadedFile
    from apps.students.models import Student, StudentDocument

    settings.PRIVATE_MEDIA_ROOT = tmp_path
    user = user_factory("documents@example.com", ["documents.view", "students.view"], "student")
    own = Student.objects.create(
        user=user, student_id="DOC-OWN", admission_number="DOC-A-OWN", first_name="Miki",
        middle_name="A", last_name="B", gender="male", date_of_birth=date(2010, 1, 1), admission_date=date(2026, 9, 1),
    )
    other = Student.objects.create(
        student_id="DOC-OTHER", admission_number="DOC-A-OTHER", first_name="Other",
        middle_name="A", last_name="B", gender="male", date_of_birth=date(2010, 1, 1), admission_date=date(2026, 9, 1),
    )
    own_document = StudentDocument.objects.create(
        student=own, document_type="birth_certificate", title="Birth certificate",
        file=SimpleUploadedFile("birth.pdf", b"%PDF-1.7\nprotected"), mime_type="application/pdf",
        file_size=18, malware_scan_status="clean", uploaded_by=user,
    )
    other_document = StudentDocument.objects.create(
        student=other, document_type="birth_certificate", title="Other certificate",
        file=SimpleUploadedFile("other.pdf", b"%PDF-1.7\nprivate"), mime_type="application/pdf",
        file_size=16, malware_scan_status="clean", uploaded_by=user,
    )
    client.force_authenticate(user)
    listing = client.get("/api/v1/student-documents/")
    assert listing.status_code == 200 and listing.data["count"] == 1
    assert "file" not in listing.data["results"][0]
    assert listing.data["results"][0]["content_url"].endswith(f"/{own_document.pk}/content/")
    content = client.get(f"/api/v1/student-documents/{own_document.pk}/content/")
    assert content.status_code == 200 and content["Cache-Control"] == "private, no-store"
    assert client.get(f"/api/v1/student-documents/{other_document.pk}/content/").status_code == 404
    student = client.get(f"/api/v1/students/{own.pk}/")
    assert student.status_code == 200 and "photo" not in student.data
