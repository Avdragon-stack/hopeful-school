import hashlib
from datetime import date
import pytest
from apps.attendance.models import AttendanceCredential, AttendanceRecord, AttendanceSession
from apps.attendance.services import record_scan
from apps.students.models import Enrollment, Student

@pytest.mark.django_db
def test_qr_scan_is_idempotent_and_prevents_duplicate(user_factory, academic_setup):
    year, _, classroom = academic_setup
    teacher = user_factory("teacher@example.com", ["attendance.manage"], "teacher")
    student = Student.objects.create(student_id="S-1", admission_number="A-1", first_name="Dawit", middle_name="T", last_name="K", gender="male", date_of_birth=date(2010,1,1), admission_date=date(2026,9,1))
    Enrollment.objects.create(student=student, academic_year=year, classroom=classroom, enrollment_date=date(2026,9,1))
    raw = "secure-qr-credential-123"
    AttendanceCredential.objects.create(student=student, credential_type="qr", token_hash=hashlib.sha256(raw.encode()).hexdigest())
    session = AttendanceSession.objects.create(classroom=classroom, date=date(2026,9,27), period_label="Daily", taken_by=teacher)
    first = record_scan(token=raw, session=session, idempotency_key="scan-1", user=teacher)
    replay = record_scan(token=raw, session=session, idempotency_key="scan-1", user=teacher)
    duplicate = record_scan(token=raw, session=session, idempotency_key="scan-2", user=teacher)
    assert first.accepted is True
    assert replay.pk == first.pk
    assert duplicate.accepted is False and duplicate.rejection_reason == "duplicate_attendance"
    assert AttendanceRecord.objects.count() == 1


@pytest.mark.django_db
def test_manual_attendance_rejects_enrollment_from_another_class(client, user_factory, academic_setup):
    from apps.academics.models import ClassRoom, Section

    year, grade, classroom = academic_setup
    principal = user_factory("principal-attendance@example.com", ["attendance.manage"], "principal")
    other_section = Section.objects.create(name="B")
    other_classroom = ClassRoom.objects.create(
        academic_year=year, grade=grade, section=other_section, name="Grade 9B", capacity=40,
    )
    student = Student.objects.create(
        student_id="S-WRONG-CLASS", admission_number="A-WRONG-CLASS", first_name="Marta",
        middle_name="T", last_name="B", gender="female", date_of_birth=date(2010, 1, 1),
        admission_date=date(2026, 9, 1),
    )
    enrollment = Enrollment.objects.create(
        student=student, academic_year=year, classroom=other_classroom,
        enrollment_date=date(2026, 9, 1), status="active",
    )
    session = AttendanceSession.objects.create(
        classroom=classroom, date=date(2026, 9, 28), period_label="Daily", taken_by=principal,
    )
    client.force_authenticate(principal)
    response = client.post("/api/v1/attendance/records/", {
        "session": str(session.id), "enrollment": str(enrollment.id), "status": "present",
    }, format="json")
    assert response.status_code == 400
    assert AttendanceRecord.objects.count() == 0
