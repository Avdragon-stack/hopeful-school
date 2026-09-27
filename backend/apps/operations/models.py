from decimal import Decimal
from django.conf import settings
from django.db import models
from apps.core.models import SoftDeleteModel, TimeStampedModel


class Author(TimeStampedModel):
    name = models.CharField(max_length=180, unique=True)
    def __str__(self): return self.name

class BookCategory(TimeStampedModel):
    name = models.CharField(max_length=100, unique=True)
    def __str__(self): return self.name

class LibraryBook(SoftDeleteModel):
    isbn = models.CharField(max_length=20, blank=True, db_index=True)
    title = models.CharField(max_length=250, db_index=True)
    authors = models.ManyToManyField(Author, related_name="books")
    category = models.ForeignKey(BookCategory, null=True, on_delete=models.SET_NULL, related_name="books")
    publisher = models.CharField(max_length=150, blank=True)
    edition = models.CharField(max_length=50, blank=True)
    publication_year = models.PositiveSmallIntegerField(null=True, blank=True)

class BookCopy(TimeStampedModel):
    class Status(models.TextChoices):
        AVAILABLE = "available", "Available"
        ON_LOAN = "on_loan", "On loan"
        LOST = "lost", "Lost"
        DAMAGED = "damaged", "Damaged"
        REPAIR = "repair", "Under repair"
    book = models.ForeignKey(LibraryBook, on_delete=models.PROTECT, related_name="copies")
    accession_number = models.CharField(max_length=50, unique=True)
    barcode = models.CharField(max_length=100, unique=True)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.AVAILABLE, db_index=True)
    location = models.CharField(max_length=100, blank=True)

class BookLoan(TimeStampedModel):
    copy = models.ForeignKey(BookCopy, on_delete=models.PROTECT, related_name="loans")
    student = models.ForeignKey("students.Student", null=True, blank=True, on_delete=models.PROTECT, related_name="book_loans")
    staff = models.ForeignKey("academics.StaffProfile", null=True, blank=True, on_delete=models.PROTECT, related_name="book_loans")
    borrowed_at = models.DateTimeField()
    due_at = models.DateTimeField(db_index=True)
    returned_at = models.DateTimeField(null=True, blank=True)
    fine_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    issued_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="issued_loans")

class Vehicle(SoftDeleteModel):
    plate_number = models.CharField(max_length=30, unique=True)
    make_model = models.CharField(max_length=120)
    year = models.PositiveSmallIntegerField(null=True, blank=True)
    capacity = models.PositiveSmallIntegerField()
    driver_name = models.CharField(max_length=160)
    driver_phone = models.CharField(max_length=30)
    driver_license = models.CharField(max_length=80)
    insurance_expires_on = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

class TransportRoute(SoftDeleteModel):
    name = models.CharField(max_length=120)
    code = models.CharField(max_length=30, unique=True)
    vehicle = models.ForeignKey(Vehicle, null=True, on_delete=models.SET_NULL, related_name="routes")
    monthly_fee = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    estimated_minutes = models.PositiveSmallIntegerField(null=True, blank=True)

class RouteStop(TimeStampedModel):
    route = models.ForeignKey(TransportRoute, on_delete=models.CASCADE, related_name="stops")
    name = models.CharField(max_length=120)
    sequence = models.PositiveSmallIntegerField()
    pickup_time = models.TimeField(null=True, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    class Meta:
        ordering = ["sequence"]
        constraints = [models.UniqueConstraint(fields=["route", "sequence"], name="unique_route_stop_sequence")]

class TransportAssignment(TimeStampedModel):
    enrollment = models.ForeignKey("students.Enrollment", on_delete=models.PROTECT, related_name="transport_assignments")
    route = models.ForeignKey(TransportRoute, on_delete=models.PROTECT, related_name="student_assignments")
    pickup_stop = models.ForeignKey(RouteStop, on_delete=models.PROTECT, related_name="pickup_assignments")
    dropoff_stop = models.ForeignKey(RouteStop, on_delete=models.PROTECT, related_name="dropoff_assignments")
    active_from = models.DateField()
    active_until = models.DateField(null=True, blank=True)

class VehicleMaintenance(TimeStampedModel):
    vehicle = models.ForeignKey(Vehicle, on_delete=models.PROTECT, related_name="maintenance_records")
    service_date = models.DateField()
    description = models.TextField()
    cost = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    next_service_date = models.DateField(null=True, blank=True)

class InventoryCategory(TimeStampedModel):
    name = models.CharField(max_length=100, unique=True)

class InventoryItem(SoftDeleteModel):
    class Condition(models.TextChoices):
        NEW = "new", "New"
        GOOD = "good", "Good"
        FAIR = "fair", "Fair"
        POOR = "poor", "Poor"
        DISPOSED = "disposed", "Disposed"
    asset_code = models.CharField(max_length=50, unique=True)
    name = models.CharField(max_length=160)
    category = models.ForeignKey(InventoryCategory, null=True, on_delete=models.SET_NULL, related_name="items")
    quantity = models.DecimalField(max_digits=12, decimal_places=2, default=1)
    purchase_date = models.DateField(null=True, blank=True)
    purchase_cost = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    location = models.CharField(max_length=120, blank=True)
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="assigned_assets")
    condition = models.CharField(max_length=15, choices=Condition.choices, default=Condition.GOOD)
    maintenance_due_on = models.DateField(null=True, blank=True)
    disposed_on = models.DateField(null=True, blank=True)

class DisciplineRecord(TimeStampedModel):
    student = models.ForeignKey("students.Student", on_delete=models.PROTECT, related_name="discipline_records")
    incident_date = models.DateField(db_index=True)
    category = models.CharField(max_length=100)
    description = models.TextField()
    action_taken = models.TextField(blank=True)
    responsible_staff = models.ForeignKey("academics.StaffProfile", null=True, on_delete=models.SET_NULL, related_name="discipline_cases")
    parent_notified_at = models.DateTimeField(null=True, blank=True)
    follow_up_on = models.DateField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="created_discipline_records")

class CounselingSession(TimeStampedModel):
    class Status(models.TextChoices):
        SCHEDULED = "scheduled", "Scheduled"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"
        NO_SHOW = "no_show", "No show"
    student = models.ForeignKey("students.Student", on_delete=models.PROTECT, related_name="counseling_sessions")
    counselor = models.ForeignKey("academics.StaffProfile", on_delete=models.PROTECT, related_name="counseling_sessions")
    scheduled_at = models.DateTimeField(db_index=True)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.SCHEDULED)
    confidential_notes = models.TextField(blank=True)
    follow_up_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="created_counseling_sessions")

class StaffLeave(TimeStampedModel):
    staff = models.ForeignKey("academics.StaffProfile", on_delete=models.PROTECT, related_name="leave_requests")
    leave_type = models.CharField(max_length=60)
    starts_on = models.DateField()
    ends_on = models.DateField()
    reason = models.TextField()
    status = models.CharField(max_length=15, choices=[("pending", "Pending"), ("approved", "Approved"), ("rejected", "Rejected")], default="pending")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="approved_leave_requests")
