from datetime import date
import pytest
from apps.core.encryption import decrypt_value
from apps.core.models import AuditLog
from apps.students.models import Student

@pytest.mark.django_db
def test_student_registration_encrypts_fayda_and_audits(client, user_factory):
    registrar = user_factory("registrar@example.com", ["students.create"], "registrar")
    client.force_authenticate(registrar)
    payload = {"student_id":"SH-2026-001", "admission_number":"ADM-001", "first_name":"Hanna", "middle_name":"Mekdes", "last_name":"Bekele", "gender":"female", "date_of_birth":"2011-04-02", "admission_date":"2026-09-01", "nationality":"Ethiopian", "status":"active", "fayda_id":"1234567890123456"}
    response = client.post("/api/v1/students/", payload, format="json")
    assert response.status_code == 201, response.data
    assert "fayda_id" not in response.data and response.data["masked_fayda"].endswith("3456")
    student = Student.objects.get(student_id="SH-2026-001")
    assert "1234567890123456" not in student.fayda_encrypted
    assert decrypt_value(student.fayda_encrypted) == "1234567890123456"
    assert AuditLog.objects.filter(actor=registrar, action="create", resource_id=str(student.id)).exists()
