from datetime import date

import pytest

from apps.core.encryption import decrypt_value
from apps.core.models import AuditLog
from apps.students.models import Student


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
