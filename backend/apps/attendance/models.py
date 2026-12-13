from django.conf import settings
from django.db import models
from apps.core.models import TimeStampedModel


class AttendanceSession(TimeStampedModel):
    classroom = models.ForeignKey("academics.ClassRoom", on_delete=models.PROTECT, related_name="attendance_sessions")
    date = models.DateField(db_index=True)
    period_label = models.CharField(max_length=40, default="Daily")
    opened_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    taken_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="attendance_sessions")
    notes = models.TextField(blank=True)
    class Meta:
        ordering = ["-date", "classroom__name"]
        constraints = [models.UniqueConstraint(fields=["classroom", "date", "period_label"], name="unique_attendance_session")]


class AttendanceRecord(TimeStampedModel):
    class Status(models.TextChoices):
        PRESENT = "present", "Present"
        ABSENT = "absent", "Absent"
        LATE = "late", "Late"
        EXCUSED = "excused", "Excused"

    class Source(models.TextChoices):
        MANUAL = "manual", "Manual"
        QR = "qr", "QR"
        RFID = "rfid", "RFID"
        BARCODE = "barcode", "Barcode"
        BIOMETRIC = "biometric", "Biometric"

    session = models.ForeignKey(AttendanceSession, on_delete=models.CASCADE, related_name="records")
    enrollment = models.ForeignKey("students.Enrollment", on_delete=models.PROTECT, related_name="attendance_records")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PRESENT, db_index=True)
    source = models.CharField(max_length=12, choices=Source.choices, default=Source.MANUAL)
    recorded_at = models.DateTimeField(auto_now_add=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="recorded_attendance")
    note = models.CharField(max_length=250, blank=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["session", "enrollment"], name="unique_student_attendance")]
        indexes = [models.Index(fields=["status", "recorded_at"])]


class AttendanceCredential(TimeStampedModel):
    class Type(models.TextChoices):
        QR = "qr", "QR"
        RFID = "rfid", "RFID"
        BARCODE = "barcode", "Barcode"

    student = models.ForeignKey("students.Student", on_delete=models.CASCADE, related_name="attendance_credentials")
    credential_type = models.CharField(max_length=12, choices=Type.choices)
    token_hash = models.CharField(max_length=64, unique=True)
    token_hint = models.CharField(max_length=12, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    issued_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(null=True, blank=True)


class AttendanceScan(TimeStampedModel):
    credential = models.ForeignKey(AttendanceCredential, null=True, on_delete=models.SET_NULL, related_name="scans")
    session = models.ForeignKey(AttendanceSession, on_delete=models.PROTECT, related_name="scans")
    attendance_record = models.ForeignKey(AttendanceRecord, null=True, blank=True, on_delete=models.SET_NULL, related_name="scans")
    idempotency_key = models.CharField(max_length=100, unique=True)
    scanned_at = models.DateTimeField(auto_now_add=True)
    device_id = models.CharField(max_length=100, blank=True)
    accepted = models.BooleanField(default=False)
    rejection_reason = models.CharField(max_length=120, blank=True)


class StaffAttendance(TimeStampedModel):
    staff = models.ForeignKey("academics.StaffProfile", on_delete=models.PROTECT, related_name="attendance_records")
    date = models.DateField(db_index=True)
    status = models.CharField(max_length=10, choices=AttendanceRecord.Status.choices)
    check_in = models.DateTimeField(null=True, blank=True)
    check_out = models.DateTimeField(null=True, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="staff_attendance_entries")
    class Meta:
        constraints = [models.UniqueConstraint(fields=["staff", "date"], name="unique_staff_attendance")]
