import hashlib
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from apps.students.models import Enrollment
from .models import AttendanceCredential, AttendanceRecord, AttendanceScan, AttendanceSession

@transaction.atomic
def record_scan(*, token: str, session: AttendanceSession, idempotency_key: str, user, device_id=""):
    prior = AttendanceScan.objects.select_for_update().filter(idempotency_key=idempotency_key).first()
    if prior:
        return prior
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    credential = AttendanceCredential.objects.select_for_update().filter(token_hash=token_hash, is_active=True).first()
    if not credential:
        return AttendanceScan.objects.create(session=session, idempotency_key=idempotency_key, device_id=device_id, accepted=False, rejection_reason="invalid_credential")
    if credential.expires_at and credential.expires_at <= timezone.now():
        return AttendanceScan.objects.create(credential=credential, session=session, idempotency_key=idempotency_key, device_id=device_id, accepted=False, rejection_reason="expired_credential")
    enrollment = Enrollment.objects.filter(student=credential.student, classroom=session.classroom, status=Enrollment.Status.ACTIVE).first()
    if not enrollment:
        return AttendanceScan.objects.create(credential=credential, session=session, idempotency_key=idempotency_key, device_id=device_id, accepted=False, rejection_reason="no_active_enrollment")
    record, created = AttendanceRecord.objects.get_or_create(session=session, enrollment=enrollment, defaults={"status": AttendanceRecord.Status.PRESENT, "source": credential.credential_type, "recorded_by": user})
    return AttendanceScan.objects.create(credential=credential, session=session, attendance_record=record, idempotency_key=idempotency_key, device_id=device_id, accepted=created, rejection_reason="" if created else "duplicate_attendance")
