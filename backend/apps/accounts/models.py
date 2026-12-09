import hashlib
from datetime import timedelta
from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone
from apps.core.models import TimeStampedModel


class User(AbstractUser):
    class AccountStatus(models.TextChoices):
        PENDING_EMAIL = "pending_email", "Pending email verification"
        ONBOARDING = "onboarding", "Onboarding"
        PENDING_APPROVAL = "pending_approval", "Pending administrator approval"
        APPROVED = "approved", "Approved; photo required"
        ACTIVE = "active", "Active"
        SUSPENDED = "suspended", "Suspended"
        REJECTED = "rejected", "Rejected"
        DELETED = "deleted", "Deleted"

    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=30, blank=True, db_index=True)
    preferred_language = models.CharField(max_length=5, choices=[("en", "English"), ("am", "Amharic")], default="en")
    email_verified_at = models.DateTimeField(null=True, blank=True)
    phone_verified_at = models.DateTimeField(null=True, blank=True)
    two_factor_enabled = models.BooleanField(default=False)
    failed_login_attempts = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    is_demo_account = models.BooleanField(default=False)
    account_status = models.CharField(max_length=24, choices=AccountStatus.choices, default=AccountStatus.ACTIVE, db_index=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="approved_accounts")
    suspended_at = models.DateTimeField(null=True, blank=True)
    suspended_by = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="suspended_accounts")
    suspension_reason = models.CharField(max_length=500, blank=True)
    status_before_suspension = models.CharField(max_length=24, blank=True)
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["username"]

    class Meta:
        constraints = [models.UniqueConstraint(Lower("email"), name="unique_user_email_case_insensitive")]

    def is_locked(self):
        return bool(self.locked_until and self.locked_until > timezone.now())

    def can_access_main_portal(self) -> bool:
        if not self.is_active or self.account_status != self.AccountStatus.ACTIVE:
            return False
        if not settings.REQUIRE_APPROVED_PHOTO_FOR_PORTAL:
            return True
        # Imported lazily to avoid coupling the account model import graph to the
        # identity app while still enforcing the photo gate at every protected API.
        from apps.identity.models import ProtectedPhoto
        return ProtectedPhoto.objects.filter(
            models.Q(expires_at__isnull=True) | models.Q(expires_at__gt=timezone.now()),
            user=self, status=ProtectedPhoto.Status.APPROVED,
        ).exists()


class Role(TimeStampedModel):
    code = models.SlugField(max_length=60, unique=True)
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    is_system = models.BooleanField(default=True)
    is_protected = models.BooleanField(default=False)
    is_self_requestable = models.BooleanField(default=False)
    authority_level = models.PositiveSmallIntegerField(
        default=4,
        validators=[MinValueValidator(1), MaxValueValidator(4)],
        help_text="1=School Owner, 2=System Administrator, 3=Department Administrator, 4=School User.",
    )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(authority_level__gte=1, authority_level__lte=4),
                name="role_authority_level_between_1_and_4",
            ),
        ]

    def __str__(self): return self.name


class AccessPermission(TimeStampedModel):
    code = models.CharField(max_length=100, unique=True)
    name = models.CharField(max_length=150)
    module = models.CharField(max_length=60, db_index=True)
    description = models.TextField(blank=True)

    def __str__(self): return self.code


class RolePermission(models.Model):
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="permission_links")
    permission = models.ForeignKey(AccessPermission, on_delete=models.CASCADE, related_name="role_links")
    class Meta:
        constraints = [models.UniqueConstraint(fields=["role", "permission"], name="unique_role_permission")]


class UserRole(TimeStampedModel):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="role_links")
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="user_links")
    expires_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    assigned_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="assigned_role_links")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "role"], name="unique_user_role")]


class LoginHistory(models.Model):
    user = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="login_history")
    email_attempted = models.EmailField(blank=True)
    successful = models.BooleanField(default=False)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=500, blank=True)
    failure_reason = models.CharField(max_length=80, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]


class VerificationToken(TimeStampedModel):
    class Purpose(models.TextChoices):
        PASSWORD_RESET = "password_reset", "Password reset"
        EMAIL = "email", "Email verification"
        PHONE = "phone", "Phone verification"
        TWO_FACTOR = "two_factor", "Two-factor authentication"

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="verification_tokens")
    purpose = models.CharField(max_length=30, choices=Purpose.choices)
    token_hash = models.CharField(max_length=64, db_index=True)
    expires_at = models.DateTimeField()
    consumed_at = models.DateTimeField(null=True, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)

    @staticmethod
    def digest(raw_token: str) -> str:
        return hashlib.sha256(raw_token.encode()).hexdigest()

    @classmethod
    def expiry(cls, minutes=30):
        return timezone.now() + timedelta(minutes=minutes)


class AccountProfile(TimeStampedModel):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="account_profile")
    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=20, choices=[("female", "Female"), ("male", "Male"), ("other", "Other"), ("undisclosed", "Prefer not to say")], blank=True)
    address = models.TextField(blank=True)
    city = models.CharField(max_length=100, blank=True)
    emergency_contact_name = models.CharField(max_length=160, blank=True)
    emergency_contact_phone = models.CharField(max_length=30, blank=True)
    privacy_notice_version = models.CharField(max_length=30, blank=True)
    privacy_accepted_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    @property
    def is_minor(self) -> bool:
        if not self.date_of_birth:
            return False
        today = timezone.localdate()
        age = today.year - self.date_of_birth.year - ((today.month, today.day) < (self.date_of_birth.month, self.date_of_birth.day))
        return age < 18


class RoleRequest(TimeStampedModel):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        CANCELLED = "cancelled", "Cancelled"

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="role_requests")
    role = models.ForeignKey(Role, on_delete=models.PROTECT, related_name="requests")
    reason = models.TextField(blank=True)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.PENDING, db_index=True)
    reviewed_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="reviewed_role_requests")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_reason = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["user"], condition=models.Q(status="pending"), name="one_pending_role_request_per_user")]


class OAuthIdentity(TimeStampedModel):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="oauth_identities")
    provider = models.CharField(max_length=30)
    subject = models.CharField(max_length=255)
    email_at_provider = models.EmailField()
    last_login_at = models.DateTimeField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["provider", "subject"], name="unique_oauth_provider_subject"),
            models.UniqueConstraint(fields=["user", "provider"], name="one_oauth_identity_per_provider"),
        ]


class LoginSession(TimeStampedModel):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="login_sessions")
    refresh_jti_hash = models.CharField(max_length=64, unique=True)
    provider = models.CharField(max_length=30, default="password")
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=500, blank=True)
    device_name = models.CharField(max_length=160, blank=True)
    expires_at = models.DateTimeField(db_index=True)
    last_seen_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True, db_index=True)
    revoke_reason = models.CharField(max_length=120, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "revoked_at", "expires_at"])]


class TwoFactorMethod(TimeStampedModel):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="two_factor_method")
    secret_encrypted = models.TextField()
    confirmed_at = models.DateTimeField(null=True, blank=True)
    recovery_code_hashes = models.JSONField(default=list, blank=True)
    last_used_counter = models.BigIntegerField(default=-1)


class TwoFactorChallenge(TimeStampedModel):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="two_factor_challenges")
    token_hash = models.CharField(max_length=64, unique=True)
    provider = models.CharField(max_length=30, default="password")
    expires_at = models.DateTimeField(db_index=True)
    consumed_at = models.DateTimeField(null=True, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=500, blank=True)
