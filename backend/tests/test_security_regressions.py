from datetime import date

import pytest

from apps.core.models import AuditLog
from apps.core.services import serializable_snapshot
from apps.students.models import Student


@pytest.mark.django_db
def test_audit_snapshots_minimize_personal_data():
    student = Student.objects.create(
        student_id="AUDIT-1", admission_number="AUDIT-A-1", first_name="Sensitive",
        middle_name="Personal", last_name="Name", gender="female", date_of_birth=date(2010, 1, 1),
        admission_date=date(2026, 9, 1), phone="+251911111111", email="private@example.com",
        current_address="Private address", medical_alert="Private medical information", status="active",
    )
    snapshot = serializable_snapshot(student)
    assert snapshot == {"account_status": "not_applicable", "status": "active"}
    assert "phone" not in snapshot and "medical_alert" not in snapshot and "date_of_birth" not in snapshot


@pytest.mark.django_db
def test_dashboard_activity_omits_detailed_audit_evidence(client, user_factory):
    auditor = user_factory("auditor@example.com", ["dashboard.view", "audit.view"], "auditor")
    AuditLog.objects.create(
        actor=auditor, action="security.test", resource_type="students.student", resource_id="private-id",
        before={"phone": "old"}, after={"phone": "new"}, ip_address="192.0.2.10",
        user_agent="sensitive-user-agent", request_id="request-private",
    )
    client.force_authenticate(auditor)
    response = client.get("/api/v1/dashboard/summary/")
    assert response.status_code == 200
    activity = response.data["recent_activity"][0]
    assert set(activity) == {"id", "actor_name", "action", "resource_type", "created_at"}
    assert "before" not in activity and "ip_address" not in activity and "user_agent" not in activity
