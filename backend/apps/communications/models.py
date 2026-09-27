from django.conf import settings
from django.db import models
from apps.core.models import SoftDeleteModel, TimeStampedModel


class Announcement(SoftDeleteModel):
    class Audience(models.TextChoices):
        ALL = "all", "Everyone"
        STAFF = "staff", "Staff"
        TEACHERS = "teachers", "Teachers"
        PARENTS = "parents", "Parents"
        STUDENTS = "students", "Students"
        CLASS = "class", "Class"

    title = models.CharField(max_length=180)
    body = models.TextField()
    audience = models.CharField(max_length=20, choices=Audience.choices, default=Audience.ALL, db_index=True)
    classroom = models.ForeignKey("academics.ClassRoom", null=True, blank=True, on_delete=models.CASCADE, related_name="announcements")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="authored_announcements")
    published_at = models.DateTimeField(null=True, blank=True, db_index=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    is_pinned = models.BooleanField(default=False)


class SchoolEvent(SoftDeleteModel):
    class Type(models.TextChoices):
        EXAM = "exam", "Exam"
        PARENT_MEETING = "parent_meeting", "Parent meeting"
        HOLIDAY = "holiday", "Holiday"
        SPORTS = "sports", "Sports"
        MEETING = "meeting", "Meeting"
        GRADUATION = "graduation", "Graduation"
        ACTIVITY = "activity", "School activity"

    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    event_type = models.CharField(max_length=30, choices=Type.choices)
    starts_at = models.DateTimeField(db_index=True)
    ends_at = models.DateTimeField()
    location = models.CharField(max_length=150, blank=True)
    audience = models.CharField(max_length=20, choices=Announcement.Audience.choices, default=Announcement.Audience.ALL)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="created_events")


class NotificationTemplate(TimeStampedModel):
    code = models.CharField(max_length=60, unique=True)
    channel = models.CharField(max_length=20, choices=[("dashboard", "Dashboard"), ("email", "Email"), ("sms", "SMS"), ("push", "Push"), ("whatsapp", "WhatsApp")])
    language = models.CharField(max_length=5, choices=[("en", "English"), ("am", "Amharic")])
    subject_template = models.CharField(max_length=180, blank=True)
    body_template = models.TextField()
    is_active = models.BooleanField(default=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["code", "channel", "language"], name="unique_notification_template")]


class Notification(TimeStampedModel):
    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        SENT = "sent", "Sent"
        DELIVERED = "delivered", "Delivered"
        FAILED = "failed", "Failed"
        READ = "read", "Read"

    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    notification_type = models.CharField(max_length=40, db_index=True)
    title = models.CharField(max_length=180)
    message = models.TextField()
    channel = models.CharField(max_length=20, default="dashboard")
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.QUEUED, db_index=True)
    action_url = models.CharField(max_length=500, blank=True)
    scheduled_for = models.DateTimeField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)
    provider_reference = models.CharField(max_length=150, blank=True)
    failure_reason = models.CharField(max_length=250, blank=True)


class Conversation(TimeStampedModel):
    subject = models.CharField(max_length=180)
    participants = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name="conversations")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="created_conversations")
    closed_at = models.DateTimeField(null=True, blank=True)


class Message(TimeStampedModel):
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="sent_messages")
    body = models.TextField()
    attachment = models.FileField(upload_to="messages/", null=True, blank=True)
    read_by = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="read_messages")
