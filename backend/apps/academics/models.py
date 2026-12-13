from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from apps.core.models import SoftDeleteModel, TimeStampedModel


class AcademicYear(TimeStampedModel):
    class Status(models.TextChoices):
        PLANNED = "planned", "Planned"
        OPEN = "open", "Open"
        CLOSED = "closed", "Closed"
        ARCHIVED = "archived", "Archived"

    name = models.CharField(max_length=20, unique=True, help_text="Example: 2026/27")
    start_date = models.DateField()
    end_date = models.DateField()
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.PLANNED, db_index=True)
    is_current = models.BooleanField(default=False)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-start_date"]
        constraints = [models.UniqueConstraint(fields=["is_current"], condition=models.Q(is_current=True), name="single_current_academic_year")]

    def clean(self):
        if self.end_date <= self.start_date:
            raise ValidationError({"end_date": "End date must follow start date."})
    def __str__(self): return self.name


class Department(SoftDeleteModel):
    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=120, unique=True)
    head = models.ForeignKey("StaffProfile", null=True, blank=True, on_delete=models.SET_NULL, related_name="headed_departments")
    def __str__(self): return self.name


class StaffProfile(SoftDeleteModel):
    class Contract(models.TextChoices):
        PERMANENT = "permanent", "Permanent"
        CONTRACT = "contract", "Contract"
        PART_TIME = "part_time", "Part time"
        TEMPORARY = "temporary", "Temporary"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="staff_profile")
    employee_id = models.CharField(max_length=30, unique=True)
    gender = models.CharField(max_length=15, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    address = models.TextField(blank=True)
    qualification = models.CharField(max_length=200, blank=True)
    specialization = models.CharField(max_length=200, blank=True)
    department = models.ForeignKey(Department, null=True, blank=True, on_delete=models.SET_NULL, related_name="staff")
    employment_date = models.DateField()
    contract_type = models.CharField(max_length=20, choices=Contract.choices, default=Contract.PERMANENT)
    photo = models.ImageField(upload_to="staff/photos/", null=True, blank=True)
    is_teacher = models.BooleanField(default=False, db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)
    def __str__(self): return f"{self.employee_id} — {self.user.get_full_name()}"


class GradeLevel(TimeStampedModel):
    code = models.CharField(max_length=10, unique=True)
    name = models.CharField(max_length=50, unique=True)
    order = models.PositiveSmallIntegerField(unique=True)
    is_active = models.BooleanField(default=True)
    def __str__(self): return self.name


class Section(TimeStampedModel):
    name = models.CharField(max_length=20, unique=True)
    def __str__(self): return self.name


class ClassRoom(SoftDeleteModel):
    class Shift(models.TextChoices):
        MORNING = "morning", "Morning"
        AFTERNOON = "afternoon", "Afternoon"
        FULL_DAY = "full_day", "Full day"

    academic_year = models.ForeignKey(AcademicYear, on_delete=models.PROTECT, related_name="classes")
    grade = models.ForeignKey(GradeLevel, on_delete=models.PROTECT, related_name="classes")
    section = models.ForeignKey(Section, on_delete=models.PROTECT, related_name="classes")
    name = models.CharField(max_length=80)
    stream = models.CharField(max_length=80, blank=True)
    room = models.CharField(max_length=50, blank=True)
    capacity = models.PositiveSmallIntegerField(default=40, validators=[MinValueValidator(1)])
    shift = models.CharField(max_length=15, choices=Shift.choices, default=Shift.FULL_DAY)
    advisor = models.ForeignKey(StaffProfile, null=True, blank=True, on_delete=models.SET_NULL, related_name="advised_classes")

    class Meta:
        ordering = ["grade__order", "section__name"]
        constraints = [models.UniqueConstraint(fields=["academic_year", "grade", "section"], condition=models.Q(deleted_at__isnull=True), name="unique_class_per_year")]
    def __str__(self): return self.name


class Subject(SoftDeleteModel):
    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=120)
    department = models.ForeignKey(Department, null=True, blank=True, on_delete=models.SET_NULL, related_name="subjects")
    credit_hours = models.DecimalField(max_digits=4, decimal_places=1, default=1)
    pass_mark = models.DecimalField(max_digits=5, decimal_places=2, default=50)
    maximum_mark = models.DecimalField(max_digits=6, decimal_places=2, default=100)
    is_active = models.BooleanField(default=True)
    def __str__(self): return f"{self.code} — {self.name}"


class SubjectOffering(TimeStampedModel):
    academic_year = models.ForeignKey(AcademicYear, on_delete=models.PROTECT, related_name="subject_offerings")
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name="offerings")
    grade = models.ForeignKey(GradeLevel, on_delete=models.PROTECT, related_name="subject_offerings")
    periods_per_week = models.PositiveSmallIntegerField(default=3)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["academic_year", "subject", "grade"], name="unique_subject_offering")]


class TeacherAssignment(TimeStampedModel):
    teacher = models.ForeignKey(StaffProfile, on_delete=models.PROTECT, related_name="teaching_assignments", limit_choices_to={"is_teacher": True})
    offering = models.ForeignKey(SubjectOffering, on_delete=models.PROTECT, related_name="teacher_assignments")
    classroom = models.ForeignKey(ClassRoom, on_delete=models.PROTECT, related_name="teacher_assignments")
    is_primary = models.BooleanField(default=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["offering", "classroom", "teacher"], name="unique_teacher_assignment")]


class TimetableSlot(TimeStampedModel):
    class Day(models.IntegerChoices):
        MONDAY = 1, "Monday"
        TUESDAY = 2, "Tuesday"
        WEDNESDAY = 3, "Wednesday"
        THURSDAY = 4, "Thursday"
        FRIDAY = 5, "Friday"
        SATURDAY = 6, "Saturday"

    academic_year = models.ForeignKey(AcademicYear, on_delete=models.PROTECT, related_name="timetable_slots")
    classroom = models.ForeignKey(ClassRoom, on_delete=models.PROTECT, related_name="timetable_slots")
    teacher_assignment = models.ForeignKey(TeacherAssignment, on_delete=models.PROTECT, related_name="timetable_slots")
    day_of_week = models.PositiveSmallIntegerField(choices=Day.choices)
    starts_at = models.TimeField()
    ends_at = models.TimeField()
    room = models.CharField(max_length=50)
    is_break = models.BooleanField(default=False)

    class Meta:
        ordering = ["day_of_week", "starts_at"]
        indexes = [models.Index(fields=["academic_year", "day_of_week", "starts_at"])]

    def clean(self):
        if self.ends_at <= self.starts_at:
            raise ValidationError({"ends_at": "End time must follow start time."})
        overlaps = TimetableSlot.objects.filter(academic_year=self.academic_year, day_of_week=self.day_of_week, starts_at__lt=self.ends_at, ends_at__gt=self.starts_at).exclude(pk=self.pk)
        teacher_id = self.teacher_assignment.teacher_id
        if overlaps.filter(teacher_assignment__teacher_id=teacher_id).exists():
            raise ValidationError("Teacher conflict at this time.")
        if overlaps.filter(classroom=self.classroom).exists():
            raise ValidationError("Class conflict at this time.")
        if self.room and overlaps.filter(room=self.room).exists():
            raise ValidationError("Room conflict at this time.")


class GradingScale(TimeStampedModel):
    name = models.CharField(max_length=100)
    academic_year = models.ForeignKey(AcademicYear, on_delete=models.PROTECT, related_name="grading_scales")
    is_default = models.BooleanField(default=False)
    rank_enabled = models.BooleanField(default=False)


class GradingBand(TimeStampedModel):
    scale = models.ForeignKey(GradingScale, on_delete=models.CASCADE, related_name="bands")
    letter = models.CharField(max_length=10)
    minimum = models.DecimalField(max_digits=5, decimal_places=2)
    maximum = models.DecimalField(max_digits=5, decimal_places=2)
    gpa = models.DecimalField(max_digits=3, decimal_places=2, null=True, blank=True)
    is_passing = models.BooleanField(default=True)
    class Meta:
        ordering = ["-minimum"]
        constraints = [models.UniqueConstraint(fields=["scale", "letter"], name="unique_grading_letter")]


class Exam(TimeStampedModel):
    class Type(models.TextChoices):
        QUIZ = "quiz", "Quiz"
        ASSIGNMENT = "assignment", "Assignment"
        MIDTERM = "midterm", "Midterm"
        FINAL = "final", "Final"
        MOCK = "mock", "Mock exam"
        NATIONAL_PREP = "national_prep", "National exam preparation"
        CUSTOM = "custom", "Custom"

    academic_year = models.ForeignKey(AcademicYear, on_delete=models.PROTECT, related_name="exams")
    classroom = models.ForeignKey(ClassRoom, on_delete=models.PROTECT, related_name="exams")
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name="exams")
    exam_type = models.CharField(max_length=20, choices=Type.choices)
    title = models.CharField(max_length=160)
    exam_date = models.DateField(db_index=True)
    starts_at = models.TimeField(null=True, blank=True)
    duration_minutes = models.PositiveSmallIntegerField()
    room = models.CharField(max_length=50, blank=True)
    maximum_mark = models.DecimalField(max_digits=6, decimal_places=2)
    weight_percent = models.DecimalField(max_digits=5, decimal_places=2)
    invigilator = models.ForeignKey(StaffProfile, null=True, blank=True, on_delete=models.SET_NULL, related_name="invigilated_exams")
    is_published = models.BooleanField(default=False)


class ExamResult(TimeStampedModel):
    exam = models.ForeignKey(Exam, on_delete=models.PROTECT, related_name="results")
    enrollment = models.ForeignKey("students.Enrollment", on_delete=models.PROTECT, related_name="exam_results")
    mark = models.DecimalField(max_digits=6, decimal_places=2)
    percentage = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    letter_grade = models.CharField(max_length=10, blank=True)
    is_passing = models.BooleanField(null=True)
    entered_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="entered_results")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="approved_results")
    approved_at = models.DateTimeField(null=True, blank=True)
    teacher_comment = models.TextField(blank=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["exam", "enrollment"], name="unique_exam_result")]

    def clean(self):
        if self.mark < 0 or self.mark > self.exam.maximum_mark:
            raise ValidationError({"mark": "Mark must be between zero and the exam maximum."})


class Assignment(SoftDeleteModel):
    teacher_assignment = models.ForeignKey(TeacherAssignment, on_delete=models.PROTECT, related_name="assignments")
    title = models.CharField(max_length=180)
    description = models.TextField()
    due_at = models.DateTimeField(db_index=True)
    maximum_mark = models.DecimalField(max_digits=6, decimal_places=2)
    attachment = models.FileField(upload_to="assignments/", null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)


class AssignmentSubmission(TimeStampedModel):
    assignment = models.ForeignKey(Assignment, on_delete=models.PROTECT, related_name="submissions")
    enrollment = models.ForeignKey("students.Enrollment", on_delete=models.PROTECT, related_name="assignment_submissions")
    file = models.FileField(upload_to="assignments/submissions/", null=True, blank=True)
    answer = models.TextField(blank=True)
    submitted_at = models.DateTimeField(auto_now_add=True)
    mark = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    feedback = models.TextField(blank=True)
    graded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="graded_submissions")
    graded_at = models.DateTimeField(null=True, blank=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["assignment", "enrollment"], name="unique_assignment_submission")]


class Certificate(TimeStampedModel):
    certificate_id = models.CharField(max_length=40, unique=True)
    enrollment = models.ForeignKey("students.Enrollment", on_delete=models.PROTECT, related_name="certificates")
    certificate_type = models.CharField(max_length=100)
    issued_on = models.DateField()
    verification_token_hash = models.CharField(max_length=64, unique=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_reason = models.TextField(blank=True)


class ReportCard(TimeStampedModel):
    enrollment = models.ForeignKey("students.Enrollment", on_delete=models.PROTECT, related_name="report_cards")
    term = models.CharField(max_length=40)
    average = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    attendance_percentage = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    teacher_comment = models.TextField(blank=True)
    principal_comment = models.TextField(blank=True)
    promotion_status = models.CharField(max_length=30, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    verification_token_hash = models.CharField(max_length=64, unique=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["enrollment", "term"], name="unique_report_card_term")]
