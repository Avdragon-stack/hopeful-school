import uuid
from pathlib import Path
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db import models
from apps.core.models import SoftDeleteModel, TimeStampedModel
from apps.core.storage import PrivateFileSystemStorage


private_document_storage = PrivateFileSystemStorage()


def validate_file_size(value):
    if value.size > 10 * 1024 * 1024:
        raise ValidationError("File size must not exceed 10 MB.")


class Guardian(SoftDeleteModel):
    class Relationship(models.TextChoices):
        FATHER = "father", "Father"
        MOTHER = "mother", "Mother"
        GUARDIAN = "guardian", "Guardian"
        OTHER = "other", "Other"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="guardian_profile")
    first_name = models.CharField(max_length=100)
    middle_name = models.CharField(max_length=100, blank=True)
    last_name = models.CharField(max_length=100)
    phone = models.CharField(max_length=30, db_index=True)
    alternate_phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    occupation = models.CharField(max_length=150, blank=True)
    employer = models.CharField(max_length=150, blank=True)
    address = models.TextField(blank=True)

    def __str__(self): return f"{self.first_name} {self.last_name}"


class Student(SoftDeleteModel):
    class Gender(models.TextChoices):
        FEMALE = "female", "Female"
        MALE = "male", "Male"
        OTHER = "other", "Other"
        UNDISCLOSED = "undisclosed", "Prefer not to say"
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        GRADUATED = "graduated", "Graduated"
        WITHDRAWN = "withdrawn", "Withdrawn"
        TRANSFERRED = "transferred", "Transferred"
        SUSPENDED = "suspended", "Suspended"

    class AccountStatus(models.TextChoices):
        PENDING_ACTIVATION = "pending_activation", "Pending account activation"
        PHOTO_REQUIRED = "photo_required", "Protected photo required"
        ACTIVE = "active", "Active"
        SUSPENDED = "suspended", "Suspended"
        NOT_APPLICABLE = "not_applicable", "No linked account"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="student_profile")
    student_id = models.CharField(max_length=30, unique=True)
    admission_number = models.CharField(max_length=40, unique=True)
    fayda_encrypted = models.TextField(blank=True)
    fayda_last_four = models.CharField(max_length=4, blank=True)
    passport_number_encrypted = models.TextField(blank=True)
    birth_certificate_number = models.CharField(max_length=80, blank=True)
    photo = models.ImageField(upload_to="students/photos/%Y/%m/", null=True, blank=True)
    first_name = models.CharField(max_length=100)
    middle_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    father_name = models.CharField(max_length=100, blank=True)
    grandfather_name = models.CharField(max_length=100, blank=True)
    gender = models.CharField(max_length=15, choices=Gender.choices)
    date_of_birth = models.DateField()
    place_of_birth = models.CharField(max_length=150, blank=True)
    nationality = models.CharField(max_length=80, default="Ethiopian")
    region = models.CharField(max_length=100, blank=True)
    zone = models.CharField(max_length=100, blank=True)
    woreda = models.CharField(max_length=100, blank=True)
    kebele = models.CharField(max_length=100, blank=True)
    city = models.CharField(max_length=100, blank=True)
    sub_city = models.CharField(max_length=100, blank=True)
    house_number = models.CharField(max_length=50, blank=True)
    current_address = models.TextField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    emergency_contact_name = models.CharField(max_length=150, blank=True)
    emergency_contact_phone = models.CharField(max_length=30, blank=True)
    admission_date = models.DateField()
    enrollment_year = models.PositiveSmallIntegerField(null=True, blank=True, db_index=True)
    account_status = models.CharField(
        max_length=24, choices=AccountStatus.choices,
        default=AccountStatus.NOT_APPLICABLE, db_index=True,
    )
    previous_school = models.CharField(max_length=200, blank=True)
    medical_alert = models.CharField(max_length=250, blank=True, help_text="Minimum emergency information only; access is restricted.")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE, db_index=True)

    class Meta:
        ordering = ["first_name", "middle_name", "last_name"]
        indexes = [models.Index(fields=["last_name", "first_name"]), models.Index(fields=["status", "admission_date"])]

    @property
    def full_name(self): return " ".join(filter(None, [self.first_name, self.middle_name, self.last_name]))
    @property
    def masked_fayda(self): return f"•••• •••• •{self.fayda_last_four}" if self.fayda_last_four else ""
    def __str__(self): return f"{self.student_id} — {self.full_name}"


class StudentGuardian(TimeStampedModel):
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="guardian_links")
    guardian = models.ForeignKey(Guardian, on_delete=models.CASCADE, related_name="student_links")
    relationship = models.CharField(max_length=20, choices=Guardian.Relationship.choices)
    is_primary = models.BooleanField(default=False)
    is_emergency_contact = models.BooleanField(default=False)
    can_pick_up = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["student", "guardian"], name="unique_student_guardian")]


class IdentityVerification(TimeStampedModel):
    class Status(models.TextChoices):
        NOT_VERIFIED = "not_verified", "Not verified"
        PENDING = "pending", "Pending"
        VERIFIED = "verified", "Verified"
        FAILED = "failed", "Failed"
        MANUAL_REVIEW = "manual_review", "Manual review"

    student = models.ForeignKey(Student, null=True, blank=True, on_delete=models.CASCADE, related_name="identity_verifications")
    provider = models.CharField(max_length=80, default="manual", help_text="Authorized provider adapter name")
    provider_reference = models.CharField(max_length=160, blank=True, db_index=True)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.NOT_VERIFIED, db_index=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="identity_requests")
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="identity_reviews")
    failure_code = models.CharField(max_length=80, blank=True)
    review_note = models.TextField(blank=True)


class AdmissionConfiguration(TimeStampedModel):
    is_open = models.BooleanField(default=False, db_index=True)
    opens_at = models.DateTimeField(null=True, blank=True)
    closes_at = models.DateTimeField(null=True, blank=True)
    application_limit = models.PositiveIntegerField(null=True, blank=True)
    instructions_en = models.TextField(blank=True)
    instructions_am = models.TextField(blank=True)
    required_fields = models.JSONField(default=list, blank=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="admission_configuration_updates",
    )

    def clean(self):
        if AdmissionConfiguration.objects.exclude(pk=self.pk).exists():
            raise ValidationError("Only one admission configuration is allowed.")
        if self.opens_at and self.closes_at and self.closes_at <= self.opens_at:
            raise ValidationError({"closes_at": "Closing time must follow opening time."})


class AdmissionGradeOption(TimeStampedModel):
    class Stream(models.TextChoices):
        GENERAL = "general", "General"
        NATURAL = "natural_science", "Natural Science"
        SOCIAL = "social_science", "Social Science"

    configuration = models.ForeignKey(AdmissionConfiguration, on_delete=models.CASCADE, related_name="grade_options")
    academic_year = models.ForeignKey("academics.AcademicYear", on_delete=models.PROTECT, related_name="admission_options")
    grade = models.ForeignKey("academics.GradeLevel", on_delete=models.PROTECT, related_name="admission_options")
    available_streams = models.JSONField(default=list, blank=True)
    application_limit = models.PositiveIntegerField(null=True, blank=True)
    is_enabled = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["grade__order"]
        constraints = [
            models.UniqueConstraint(
                fields=["configuration", "academic_year", "grade"],
                name="unique_admission_grade_option",
            ),
        ]

    def clean(self):
        invalid = set(self.available_streams) - set(self.Stream.values)
        if invalid:
            raise ValidationError({"available_streams": f"Unsupported streams: {', '.join(sorted(invalid))}."})
        try:
            grade_number = int("".join(character for character in self.grade.code if character.isdigit()))
        except ValueError:
            grade_number = 0
        if grade_number not in {9, 10, 11, 12}:
            raise ValidationError({"grade": "Public admission is available only for Grades 9 through 12."})
        if grade_number in {9, 10} and any(stream != self.Stream.GENERAL for stream in self.available_streams):
            raise ValidationError({"available_streams": "Grades 9 and 10 use the general stream."})


class AdmissionDocumentRequirement(TimeStampedModel):
    configuration = models.ForeignKey(AdmissionConfiguration, on_delete=models.CASCADE, related_name="document_requirements")
    code = models.SlugField(max_length=60)
    title_en = models.CharField(max_length=150)
    title_am = models.CharField(max_length=150)
    required = models.BooleanField(default=True)
    allowed_extensions = models.JSONField(default=list)
    max_size_bytes = models.PositiveIntegerField(default=10 * 1024 * 1024)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order", "title_en"]
        constraints = [
            models.UniqueConstraint(fields=["configuration", "code"], name="unique_admission_document_requirement"),
        ]


class AdmissionApplication(SoftDeleteModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SUBMITTED = "submitted", "Submitted"
        REVIEW = "review", "Under review"
        MORE_INFO_REQUIRED = "more_info_required", "More information required"
        CORRECTION_REQUIRED = "correction_required", "Returned for correction"
        APPROVED = "approved", "Approved for enrollment"
        REJECTED = "rejected", "Rejected"
        ENROLLED = "enrolled", "Enrolled"
        # Legacy states remain readable so existing data is never invalidated.
        VERIFICATION = "verification", "Verification"
        INTERVIEW = "interview", "Interview"
        WAITLISTED = "waitlisted", "Waitlisted"
        ACCEPTED = "accepted", "Accepted (legacy)"
        PAYMENT = "payment", "Awaiting payment"

    application_number = models.CharField(max_length=40, unique=True)
    academic_year = models.ForeignKey("academics.AcademicYear", on_delete=models.PROTECT, related_name="applications")
    applying_grade = models.ForeignKey("academics.GradeLevel", on_delete=models.PROTECT, related_name="applications")
    first_name = models.CharField(max_length=100)
    middle_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    gender = models.CharField(max_length=15, choices=Student.Gender.choices)
    date_of_birth = models.DateField()
    contact_number = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    residential_address = models.TextField(blank=True)
    guardian_name = models.CharField(max_length=200)
    guardian_relationship = models.CharField(max_length=20, choices=Guardian.Relationship.choices, default=Guardian.Relationship.GUARDIAN)
    guardian_phone = models.CharField(max_length=30, db_index=True)
    guardian_address = models.TextField(blank=True)
    previous_school = models.CharField(max_length=200, blank=True)
    previous_grade = models.CharField(max_length=30, blank=True)
    requested_stream = models.CharField(max_length=30, choices=AdmissionGradeOption.Stream.choices, default=AdmissionGradeOption.Stream.GENERAL)
    applicant_token_hash = models.CharField(max_length=64, blank=True, db_index=True)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT, db_index=True)
    admission_test_score = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    interview_at = models.DateTimeField(null=True, blank=True)
    interview_note = models.TextField(blank=True)
    decision_note = models.TextField(blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    review_started_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="reviewed_admission_applications",
    )
    correction_requested_at = models.DateTimeField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    enrolled_student = models.OneToOneField(Student, null=True, blank=True, on_delete=models.SET_NULL, related_name="application")


def application_document_upload_path(instance, filename):
    safe_name = Path(filename).name
    return f"admissions/{instance.application.application_number}/{instance.document_type}/{safe_name}"


class ApplicationDocument(TimeStampedModel):
    application = models.ForeignKey(AdmissionApplication, on_delete=models.CASCADE, related_name="documents")
    requirement = models.ForeignKey(
        AdmissionDocumentRequirement, null=True, blank=True, on_delete=models.PROTECT,
        related_name="application_documents",
    )
    document_type = models.SlugField(max_length=60)
    title = models.CharField(max_length=150)
    file = models.FileField(storage=private_document_storage, upload_to=application_document_upload_path)
    original_name = models.CharField(max_length=255)
    mime_type = models.CharField(max_length=100)
    file_size = models.PositiveBigIntegerField()
    malware_scan_status = models.CharField(max_length=20, default="pending", db_index=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    is_current = models.BooleanField(default=True, db_index=True)
    replaces = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="replacement_versions",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["application", "document_type"],
                condition=models.Q(is_current=True),
                name="one_current_application_document_type",
            ),
        ]


class ApplicationStatusEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    application = models.ForeignKey(AdmissionApplication, on_delete=models.PROTECT, related_name="status_events")
    from_status = models.CharField(max_length=30, blank=True)
    to_status = models.CharField(max_length=30)
    message = models.CharField(max_length=1000, blank=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="admission_status_events",
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["created_at"]

    def save(self, *args, **kwargs):
        if self.pk and ApplicationStatusEvent.objects.filter(pk=self.pk).exists():
            raise ValidationError("Admission status events are immutable.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Admission status events are immutable.")


class Enrollment(SoftDeleteModel):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        PROMOTED = "promoted", "Promoted"
        REPEATED = "repeated", "Repeated"
        TRANSFERRED = "transferred", "Transferred"
        WITHDRAWN = "withdrawn", "Withdrawn"
        COMPLETED = "completed", "Completed"

    student = models.ForeignKey(Student, on_delete=models.PROTECT, related_name="enrollments")
    academic_year = models.ForeignKey("academics.AcademicYear", on_delete=models.PROTECT, related_name="enrollments")
    classroom = models.ForeignKey("academics.ClassRoom", on_delete=models.PROTECT, related_name="enrollments")
    enrollment_date = models.DateField()
    stream = models.CharField(max_length=30, choices=AdmissionGradeOption.Stream.choices, default=AdmissionGradeOption.Stream.GENERAL)
    roll_number = models.CharField(max_length=20, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE, db_index=True)
    promotion_note = models.TextField(blank=True)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="enrollment_decisions")
    decision_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["student", "academic_year"], condition=models.Q(deleted_at__isnull=True), name="one_enrollment_per_student_year")]
        indexes = [models.Index(fields=["academic_year", "classroom", "status"])]


class StudentIDCounter(TimeStampedModel):
    year = models.PositiveSmallIntegerField(unique=True)
    last_number = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-year"]
        constraints = [
            models.CheckConstraint(condition=models.Q(last_number__gte=0), name="student_id_counter_nonnegative"),
        ]


class StudentIDHistory(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    student = models.OneToOneField(Student, on_delete=models.PROTECT, related_name="student_id_history")
    generated_student_id = models.CharField(max_length=30, unique=True)
    enrollment_year = models.PositiveSmallIntegerField(db_index=True)
    sequence_number = models.PositiveIntegerField(null=True, blank=True)
    generated_at = models.DateTimeField(auto_now_add=True)
    generated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL,
        related_name="generated_student_ids",
    )

    class Meta:
        ordering = ["-generated_at"]
        constraints = [
            models.UniqueConstraint(fields=["enrollment_year", "sequence_number"], name="unique_student_id_sequence_per_year"),
        ]

    def save(self, *args, **kwargs):
        if self.pk and StudentIDHistory.objects.filter(pk=self.pk).exists():
            raise ValidationError("Student ID history is immutable.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Student ID history is immutable.")


class StudentAccountActivation(TimeStampedModel):
    student = models.OneToOneField(Student, on_delete=models.CASCADE, related_name="account_activation")
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField(db_index=True)
    consumed_at = models.DateTimeField(null=True, blank=True)
    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL,
        related_name="issued_student_activations",
    )


def document_upload_path(instance, filename):
    return f"students/documents/{instance.student_id}/{instance.document_type}/{Path(filename).name}"


class StudentDocument(SoftDeleteModel):
    class Type(models.TextChoices):
        BIRTH = "birth_certificate", "Birth certificate"
        ID = "identity", "Identity document"
        PREVIOUS = "previous_school", "Previous school certificate"
        TRANSCRIPT = "transcript", "Transcript"
        PHOTO = "photo", "Passport photo"
        MEDICAL = "medical", "Medical document"
        PARENT = "parent", "Parent document"
        OTHER = "other", "Other"

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="documents")
    document_type = models.CharField(max_length=30, choices=Type.choices)
    title = models.CharField(max_length=150)
    file = models.FileField(storage=private_document_storage, upload_to=document_upload_path, validators=[validate_file_size, FileExtensionValidator(["pdf", "jpg", "jpeg", "png", "docx"])])
    mime_type = models.CharField(max_length=100)
    file_size = models.PositiveBigIntegerField()
    expires_on = models.DateField(null=True, blank=True, db_index=True)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="uploaded_student_documents")
    is_confidential = models.BooleanField(default=False)
    malware_scan_status = models.CharField(max_length=20, default="pending")
