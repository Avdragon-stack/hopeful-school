from datetime import date

import pytest

from apps.core.encryption import decrypt_value
from apps.core.models import AuditLog
from apps.students.models import Guardian, Student, StudentGuardian


@pytest.mark.django_db
def test_student_ids_cannot_be_manually_created_or_changed_and_fayda_is_encrypted(client, user_factory):
    registrar = user_factory("registrar@example.com", ["students.create", "students.update"], "registrar")
    client.force_authenticate(registrar)
    attempted = client.post("/api/v1/students/", {
        "student_id": "MANUAL-001", "admission_number": "ADM-MANUAL",
        "first_name": "Hanna", "middle_name": "Mekdes", "last_name": "Bekele",
        "gender": "female", "date_of_birth": "2011-04-02", "admission_date": "2026-09-01",
    }, format="json")
    assert attempted.status_code == 405

    student = Student.objects.create(
        student_id="HGA-0001-26", admission_number="ADM-001", first_name="Hanna",
        middle_name="Mekdes", last_name="Bekele", gender="female", date_of_birth=date(2011, 4, 2),
        admission_date=date(2026, 9, 1), enrollment_year=2026,
    )
    response = client.patch(f"/api/v1/students/{student.id}/", {
        "student_id": "MANUAL-CHANGED", "fayda_id": "1234567890123456",
    }, format="json")
    assert response.status_code == 200, response.data
    student.refresh_from_db()
    assert student.student_id == "HGA-0001-26"
    assert "fayda_id" not in response.data and response.data["masked_fayda"].endswith("3456")
    assert "1234567890123456" not in student.fayda_encrypted
    assert decrypt_value(student.fayda_encrypted) == "1234567890123456"
    assert AuditLog.objects.filter(actor=registrar, action="update", resource_id=str(student.id)).exists()


@pytest.mark.django_db
def test_student_csv_export_is_scoped_safe_and_read_only(client, user_factory):
    parent = user_factory("export-parent@example.com", ["students.view"], "parent-guardian")
    guardian = Guardian.objects.create(
        user=parent, first_name="Parent", middle_name="A", last_name="Guardian", phone="+251911000111",
    )
    own = Student.objects.create(
        student_id="=HGA-EXPORT", admission_number="EXPORT-OWN", first_name="=Formula",
        middle_name="M", last_name="Student", gender="female", date_of_birth=date(2010, 1, 1),
        admission_date=date(2026, 9, 1),
    )
    other = Student.objects.create(
        student_id="HGA-HIDDEN", admission_number="EXPORT-HIDDEN", first_name="Private",
        middle_name="M", last_name="Student", gender="male", date_of_birth=date(2010, 1, 1),
        admission_date=date(2026, 9, 1),
    )
    StudentGuardian.objects.create(
        student=own, guardian=guardian, relationship="mother", is_primary=True,
    )
    before = list(Student.objects.order_by("id").values_list("id", "student_id", "updated_at"))
    client.force_authenticate(parent)
    response = client.get("/api/v1/students/export/")
    body = b"".join(response.streaming_content).decode("utf-8-sig")

    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/csv")
    assert response["Cache-Control"] == "private, no-store"
    assert "attachment;" in response["Content-Disposition"]
    assert "'=HGA-EXPORT" in body and "'=Formula M Student" in body
    assert "+251911000111" in body
    assert other.student_id not in body
    assert list(Student.objects.order_by("id").values_list("id", "student_id", "updated_at")) == before
    assert AuditLog.objects.count() == 0


@pytest.mark.django_db
def test_student_export_requires_student_view_permission(client, user_factory):
    user = user_factory("no-export@example.com", ["search.use"], "no-export")
    client.force_authenticate(user)
    assert client.get("/api/v1/students/export/").status_code == 403
