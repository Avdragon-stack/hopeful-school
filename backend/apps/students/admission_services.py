import hashlib
import secrets
import threading
from contextlib import nullcontext
from dataclasses import dataclass
from datetime import date

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, connection, transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.accounts.models import Role, User, UserRole
from apps.academics.models import ClassRoom
from .models import (
    AdmissionApplication, ApplicationStatusEvent, Enrollment, Guardian, Student,
    StudentAccountActivation, StudentGuardian, StudentIDCounter, StudentIDHistory,
)


STUDENT_ID_PREFIX = "HGA"
STUDENT_ID_WIDTH = 4
_SQLITE_ID_LOCK = threading.RLock()


def _sqlite_id_lock():
    # SQLite has no SELECT FOR UPDATE. A development server process therefore
    # serializes the complete reservation/enrollment transaction. Production
    # PostgreSQL relies on database row locks and uniqueness constraints.
    return _SQLITE_ID_LOCK if connection.vendor == "sqlite" else nullcontext()


@dataclass(frozen=True)
class EnrollmentResult:
    student: Student
    enrollment: Enrollment
    activation_token: str | None


def format_student_id(year: int, sequence: int) -> str:
    if not 1 <= sequence < 10**STUDENT_ID_WIDTH:
        raise ValidationError("The annual HGA Student ID sequence has been exhausted.")
    return f"{STUDENT_ID_PREFIX}-{sequence:0{STUDENT_ID_WIDTH}d}-{year % 100:02d}"


@transaction.atomic
def _reserve_student_id(enrollment_year: int) -> tuple[str, int]:
    """Reserve the next annual number inside the caller's atomic transaction.

    PostgreSQL obtains a row lock. SQLite serializes the counter update in its
    write transaction. The unique year and history constraints are the final
    duplicate-prevention boundary on both databases.
    """

    try:
        counter, _ = StudentIDCounter.objects.get_or_create(year=enrollment_year, defaults={"last_number": 0})
    except IntegrityError:
        counter = StudentIDCounter.objects.get(year=enrollment_year)
    counter = StudentIDCounter.objects.select_for_update().get(pk=counter.pk)
    counter.last_number += 1
    student_id = format_student_id(enrollment_year, counter.last_number)
    counter.save(update_fields=["last_number", "updated_at"])
    return student_id, counter.last_number


def reserve_student_id(enrollment_year: int) -> tuple[str, int]:
    with _sqlite_id_lock():
        return _reserve_student_id(enrollment_year)


def add_status_event(application, *, to_status: str, actor=None, message="") -> None:
    ApplicationStatusEvent.objects.create(
        application=application,
        from_status=application.status,
        to_status=to_status,
        actor=actor,
        message=message[:1000],
    )
    application.status = to_status


def new_application_credentials() -> tuple[str, str, str]:
    year = timezone.localdate().year
    reference = f"HGA-APP-{year}-{secrets.token_hex(4).upper()}"
    token = secrets.token_urlsafe(32)
    return reference, token, hashlib.sha256(token.encode()).hexdigest()


def applicant_token_matches(application: AdmissionApplication, raw_token: str) -> bool:
    if not raw_token or not application.applicant_token_hash:
        return False
    return secrets.compare_digest(application.applicant_token_hash, hashlib.sha256(raw_token.encode()).hexdigest())


def issue_student_activation(student: Student, actor) -> str:
    if not student.user_id:
        raise ValidationError("This student does not have an account to activate.")
    if not StudentIDHistory.objects.filter(student=student).exists() or not student.enrollments.filter(
        status=Enrollment.Status.ACTIVE,
    ).exists():
        raise ValidationError("Enrollment and permanent Student ID generation must be complete first.")
    now = timezone.now()
    raw_token = secrets.token_urlsafe(36)
    StudentAccountActivation.objects.update_or_create(
        student=student,
        defaults={
            "token_hash": hashlib.sha256(raw_token.encode()).hexdigest(),
            "expires_at": now + timezone.timedelta(days=7),
            "consumed_at": None,
            "issued_by": actor,
        },
    )
    return raw_token


@transaction.atomic
def _confirm_application_enrollment(
    *, application: AdmissionApplication, classroom: ClassRoom,
    enrollment_date: date, stream: str, actor,
) -> EnrollmentResult:
    application = AdmissionApplication.objects.select_for_update().select_related(
        "academic_year", "applying_grade",
    ).get(pk=application.pk)
    if application.status not in {AdmissionApplication.Status.APPROVED, AdmissionApplication.Status.ACCEPTED}:
        raise ValidationError("Only an approved application can be enrolled.")
    if application.enrolled_student_id:
        raise ValidationError("This application is already enrolled.")
    if classroom.academic_year_id != application.academic_year_id:
        raise ValidationError({"classroom": "The class does not belong to the approved academic year."})
    if classroom.grade_id != application.applying_grade_id:
        raise ValidationError({"classroom": "The class does not match the approved grade."})
    if stream != application.requested_stream:
        raise ValidationError({"stream": "Enrollment stream must match the approved application stream."})

    enrollment_year = enrollment_date.year
    student_id, sequence = reserve_student_id(enrollment_year)
    email = application.email.strip().lower()
    user = None
    activation_token = None
    if email:
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError({"email": "This email already belongs to an account. Resolve the account link before enrollment."})
        user = User.objects.create_user(
            username=student_id.lower(), email=email,
            first_name=application.first_name, last_name=application.last_name,
            account_status=User.AccountStatus.PENDING_EMAIL,
        )
        user.set_unusable_password()
        user.save(update_fields=["password"])
        role = Role.objects.filter(code="student").first()
        if not role:
            raise ValidationError("The Student role is not configured.")
        UserRole.objects.create(user=user, role=role, assigned_by=actor)

    student = Student.objects.create(
        user=user,
        student_id=student_id,
        admission_number=application.application_number,
        first_name=application.first_name,
        middle_name=application.middle_name,
        last_name=application.last_name,
        gender=application.gender,
        date_of_birth=application.date_of_birth,
        current_address=application.residential_address,
        phone=application.contact_number,
        email=email,
        admission_date=enrollment_date,
        enrollment_year=enrollment_year,
        account_status=Student.AccountStatus.PENDING_ACTIVATION if user else Student.AccountStatus.NOT_APPLICABLE,
        previous_school=application.previous_school,
    )
    StudentIDHistory.objects.create(
        student=student,
        generated_student_id=student_id,
        enrollment_year=enrollment_year,
        sequence_number=sequence,
        generated_by=actor,
    )
    guardian = Guardian.objects.filter(phone=application.guardian_phone).order_by("created_at").first()
    if not guardian:
        names = application.guardian_name.split()
        guardian = Guardian.objects.create(
            first_name=names[0],
            middle_name=" ".join(names[1:-1]),
            last_name=names[-1] if len(names) > 1 else "",
            phone=application.guardian_phone,
            address=application.guardian_address,
        )
    StudentGuardian.objects.get_or_create(
        student=student, guardian=guardian,
        defaults={
            "relationship": application.guardian_relationship,
            "is_primary": True, "is_emergency_contact": True,
        },
    )
    enrollment = Enrollment.objects.create(
        student=student,
        academic_year=application.academic_year,
        classroom=classroom,
        enrollment_date=enrollment_date,
        stream=stream,
        status=Enrollment.Status.ACTIVE,
        decided_by=actor,
        decision_at=timezone.now(),
    )
    if user:
        activation_token = issue_student_activation(student, actor)
    add_status_event(application, to_status=AdmissionApplication.Status.ENROLLED, actor=actor, message="Enrollment confirmed and permanent Student ID generated.")
    application.enrolled_student = student
    application.decided_at = timezone.now()
    application.save(update_fields=["status", "enrolled_student", "decided_at", "updated_at"])
    return EnrollmentResult(student=student, enrollment=enrollment, activation_token=activation_token)


def confirm_application_enrollment(
    *, application: AdmissionApplication, classroom: ClassRoom,
    enrollment_date: date, stream: str, actor,
) -> EnrollmentResult:
    with _sqlite_id_lock():
        return _confirm_application_enrollment(
            application=application, classroom=classroom,
            enrollment_date=enrollment_date, stream=stream, actor=actor,
        )


@transaction.atomic
def activate_student_account(*, token: str, password: str) -> Student:
    activation = StudentAccountActivation.objects.select_for_update().select_related("student__user").filter(
        token_hash=hashlib.sha256(token.encode()).hexdigest(), consumed_at__isnull=True,
    ).first()
    if not activation or activation.expires_at <= timezone.now():
        activation_error = "This activation link is invalid or expired."
        raise ValidationError({"token": activation_error})
    student = activation.student
    user = student.user
    if not user or not StudentIDHistory.objects.filter(student=student).exists() or not student.enrollments.filter(status=Enrollment.Status.ACTIVE).exists():
        raise ValidationError("Enrollment and Student ID generation must be complete before account activation.")
    try:
        validate_password(password, user=user)
    except DjangoValidationError as exc:
        raise ValidationError({"password": list(exc.messages)}) from exc
    user.set_password(password)
    user.email_verified_at = timezone.now()
    user.account_status = User.AccountStatus.APPROVED
    user.save(update_fields=["password", "email_verified_at", "account_status"])
    student.account_status = Student.AccountStatus.PHOTO_REQUIRED
    student.save(update_fields=["account_status", "updated_at"])
    activation.consumed_at = timezone.now()
    activation.save(update_fields=["consumed_at", "updated_at"])
    return student
