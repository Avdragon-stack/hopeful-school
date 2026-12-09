import hashlib
import secrets
from datetime import datetime, timezone as dt_timezone

from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken, TokenError

from apps.core.services import client_ip
from .models import AccessPermission, AccountProfile, LoginHistory, LoginSession, Role, RoleRequest, User
from .permissions import user_permission_codes
from .services import (
    create_two_factor_challenge, hash_value, issue_token_pair,
)


class AccountProfileSerializer(serializers.ModelSerializer):
    is_minor = serializers.BooleanField(read_only=True)

    class Meta:
        model = AccountProfile
        fields = (
            "date_of_birth", "gender", "address", "city", "emergency_contact_name",
            "emergency_contact_phone", "privacy_notice_version", "privacy_accepted_at",
            "completed_at", "is_minor",
        )
        read_only_fields = ("privacy_accepted_at", "completed_at", "is_minor")


class UserSerializer(serializers.ModelSerializer):
    roles = serializers.SerializerMethodField()
    permissions = serializers.SerializerMethodField()
    full_name = serializers.SerializerMethodField()
    onboarding_step = serializers.SerializerMethodField()
    account_profile = AccountProfileSerializer(read_only=True)

    class Meta:
        model = User
        fields = (
            "id", "email", "username", "first_name", "last_name", "full_name", "phone",
            "preferred_language", "roles", "permissions", "is_demo_account", "account_status",
            "email_verified_at", "two_factor_enabled", "onboarding_step", "account_profile",
        )
        read_only_fields = fields

    def get_roles(self, obj) -> list[str]:
        return list(obj.role_links.filter(is_active=True).values_list("role__name", flat=True))

    def get_permissions(self, obj) -> list[str]:
        return sorted(user_permission_codes(obj))

    def get_full_name(self, obj) -> str:
        return obj.get_full_name() or obj.username

    def get_onboarding_step(self, obj) -> str:
        if not obj.email_verified_at:
            return "email_verification"
        if not hasattr(obj, "account_profile") or not obj.account_profile.completed_at:
            return "profile"
        request = obj.role_requests.filter(status=RoleRequest.Status.PENDING).first()
        if request:
            return "admin_approval"
        if obj.account_status == User.AccountStatus.APPROVED:
            return "live_photo"
        if obj.account_status == User.AccountStatus.ACTIVE:
            return "complete"
        return obj.account_status


class AccessPermissionSerializer(serializers.ModelSerializer):
    class Meta:
        model = AccessPermission
        fields = ("id", "code", "name", "module", "description")
        read_only_fields = fields


class RoleAdminSerializer(serializers.ModelSerializer):
    permissions = serializers.SerializerMethodField()

    class Meta:
        model = Role
        fields = (
            "id", "code", "name", "description", "authority_level", "is_system",
            "is_protected", "is_self_requestable", "permissions",
        )
        read_only_fields = ("id", "code", "authority_level", "is_system", "is_protected", "permissions")

    def get_permissions(self, obj) -> list[str]:
        return list(obj.permission_links.order_by("permission__code").values_list("permission__code", flat=True))


class RolePermissionsUpdateSerializer(serializers.Serializer):
    permission_codes = serializers.ListField(
        child=serializers.CharField(max_length=100), allow_empty=True, max_length=250,
    )

    def validate_permission_codes(self, value):
        normalized = list(dict.fromkeys(value))
        found = set(AccessPermission.objects.filter(code__in=normalized).values_list("code", flat=True))
        missing = sorted(set(normalized) - found)
        if missing:
            raise serializers.ValidationError(f"Unknown permissions: {', '.join(missing)}")
        return normalized


class UserRoleAssignmentSerializer(serializers.Serializer):
    role_code = serializers.SlugField(max_length=60)
    expires_at = serializers.DateTimeField(required=False, allow_null=True)

    def validate_role_code(self, value):
        if not Role.objects.filter(code=value).exists():
            raise serializers.ValidationError("Role not found.")
        return value

    def validate_expires_at(self, value):
        if value and value <= timezone.now():
            raise serializers.ValidationError("Role expiry must be in the future.")
        return value


class SignupSerializer(serializers.Serializer):
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, min_length=10, trim_whitespace=False)
    privacy_accepted = serializers.BooleanField()

    def validate_email(self, value):
        value = value.strip().lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("An account already exists for this email address.")
        return value

    def validate_password(self, value):
        validate_password(value)
        return value

    def validate_privacy_accepted(self, value):
        if value is not True:
            raise serializers.ValidationError("You must accept the privacy notice to create an account.")
        return value

    def create(self, validated_data):
        validated_data.pop("privacy_accepted")
        email = validated_data.pop("email")
        password = validated_data.pop("password")
        username = f"hga-{secrets.token_hex(8)}"
        return User.objects.create_user(
            username=username, email=email, password=password,
            account_status=User.AccountStatus.PENDING_EMAIL, **validated_data,
        )


class EmailTokenSerializer(serializers.Serializer):
    token = serializers.CharField(min_length=20, max_length=300, trim_whitespace=True)


class EmailRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetConfirmSerializer(EmailTokenSerializer):
    password = serializers.CharField(write_only=True, min_length=10, trim_whitespace=False)

    def validate_password(self, value):
        validate_password(value)
        return value


class OnboardingProfileSerializer(serializers.Serializer):
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150)
    phone = serializers.CharField(max_length=30)
    preferred_language = serializers.ChoiceField(choices=User._meta.get_field("preferred_language").choices)
    date_of_birth = serializers.DateField()
    gender = serializers.ChoiceField(choices=AccountProfile._meta.get_field("gender").choices)
    address = serializers.CharField(max_length=1000)
    city = serializers.CharField(max_length=100, default="Addis Ababa")
    emergency_contact_name = serializers.CharField(max_length=160, required=False, allow_blank=True)
    emergency_contact_phone = serializers.CharField(max_length=30, required=False, allow_blank=True)
    role_code = serializers.SlugField(max_length=60)
    role_reason = serializers.CharField(max_length=1000, required=False, allow_blank=True)
    privacy_accepted = serializers.BooleanField()

    def validate_role_code(self, value):
        if not Role.objects.filter(code=value, is_self_requestable=True).exists():
            raise serializers.ValidationError("This role cannot be requested during registration.")
        return value

    def validate_privacy_accepted(self, value):
        if value is not True:
            raise serializers.ValidationError("The privacy notice must be accepted.")
        return value

    @transaction.atomic
    def save(self, **kwargs):
        user = self.context["request"].user
        if not user.email_verified_at:
            raise serializers.ValidationError("Verify your email before completing your profile.")
        if user.account_status in {User.AccountStatus.SUSPENDED, User.AccountStatus.DELETED, User.AccountStatus.REJECTED}:
            raise serializers.ValidationError("This account cannot continue onboarding.")
        role = Role.objects.get(code=self.validated_data["role_code"], is_self_requestable=True)
        user.first_name = self.validated_data["first_name"].strip()
        user.last_name = self.validated_data["last_name"].strip()
        user.phone = self.validated_data["phone"].strip()
        user.preferred_language = self.validated_data["preferred_language"]
        user.account_status = User.AccountStatus.PENDING_APPROVAL
        user.save(update_fields=["first_name", "last_name", "phone", "preferred_language", "account_status"])
        profile, _ = AccountProfile.objects.update_or_create(
            user=user,
            defaults={
                "date_of_birth": self.validated_data["date_of_birth"],
                "gender": self.validated_data["gender"], "address": self.validated_data["address"],
                "city": self.validated_data["city"],
                "emergency_contact_name": self.validated_data.get("emergency_contact_name", ""),
                "emergency_contact_phone": self.validated_data.get("emergency_contact_phone", ""),
                "privacy_notice_version": "hga-privacy-v1",
                "privacy_accepted_at": timezone.now(), "completed_at": timezone.now(),
            },
        )
        RoleRequest.objects.filter(user=user, status=RoleRequest.Status.PENDING).update(
            status=RoleRequest.Status.CANCELLED, reviewed_at=timezone.now(), review_reason="Superseded by a new request",
        )
        role_request = RoleRequest.objects.create(
            user=user, role=role, reason=self.validated_data.get("role_reason", ""),
        )
        return profile, role_request


class RoleRequestSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    role_code = serializers.CharField(source="role.code", read_only=True)
    role_name = serializers.CharField(source="role.name", read_only=True)
    reviewed_by_name = serializers.CharField(source="reviewed_by.get_full_name", read_only=True)

    class Meta:
        model = RoleRequest
        fields = (
            "id", "user", "role_code", "role_name", "reason", "status", "reviewed_by_name",
            "reviewed_at", "review_reason", "created_at", "updated_at",
        )
        read_only_fields = fields


class RoleReviewSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=1000, required=False, allow_blank=True)


class AccountActionSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=500)


class SessionSerializer(serializers.ModelSerializer):
    current = serializers.SerializerMethodField()

    class Meta:
        model = LoginSession
        fields = ("id", "provider", "ip_address", "device_name", "created_at", "last_seen_at", "expires_at", "revoked_at", "current")
        read_only_fields = fields

    def get_current(self, obj) -> bool:
        current_hash = self.context.get("current_jti_hash", "")
        return bool(current_hash and obj.refresh_jti_hash == current_hash)


class LogoutRequestSerializer(serializers.Serializer):
    refresh = serializers.CharField()


class TwoFactorCodeSerializer(serializers.Serializer):
    code = serializers.RegexField(r"^\d{6}$")


class TwoFactorLoginSerializer(serializers.Serializer):
    challenge = serializers.CharField(min_length=20, max_length=300)
    code = serializers.RegexField(r"^(?:\d{6}|[A-Fa-f0-9]{10})$")


class GoogleCompleteSerializer(serializers.Serializer):
    code = serializers.CharField(min_length=5)
    code_verifier = serializers.CharField(min_length=43, max_length=128)
    redirect_uri = serializers.URLField()
    nonce = serializers.CharField(min_length=20, max_length=200)


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(trim_whitespace=False)

    def validate(self, attrs):
        request = self.context.get("request")
        email = attrs.get("email", "").strip().lower()
        user = User.objects.filter(email__iexact=email).first()
        history = {
            "user": user, "email_attempted": email, "ip_address": client_ip(request),
            "user_agent": request.META.get("HTTP_USER_AGENT", "")[:500],
        }
        if user and user.is_locked():
            LoginHistory.objects.create(**history, successful=False, failure_reason="locked")
            raise AuthenticationFailed("Account is temporarily locked. Try again later.", code="account_locked")
        authenticated = authenticate(request=request, email=email, password=attrs.get("password"))
        if not authenticated:
            if user:
                # Commit the counter before raising AuthenticationFailed. The
                # row lock prevents concurrent guesses from losing increments.
                with transaction.atomic():
                    locked_user = User.objects.select_for_update().get(pk=user.pk)
                    locked_user.failed_login_attempts += 1
                    if locked_user.failed_login_attempts >= 5:
                        locked_user.locked_until = timezone.now() + timezone.timedelta(minutes=15)
                    locked_user.save(update_fields=["failed_login_attempts", "locked_until"])
            LoginHistory.objects.create(**history, successful=False, failure_reason="invalid_credentials")
            raise AuthenticationFailed("No active account found with the given credentials", code="authentication_failed")
        user = authenticated
        if user.account_status in {User.AccountStatus.SUSPENDED, User.AccountStatus.DELETED, User.AccountStatus.REJECTED}:
            LoginHistory.objects.create(**history, successful=False, failure_reason=user.account_status)
            raise AuthenticationFailed("This account cannot sign in. Contact the school administrator.", code="account_unavailable")
        with transaction.atomic():
            user = User.objects.select_for_update().get(pk=user.pk)
            user.failed_login_attempts = 0
            user.locked_until = None
            user.save(update_fields=["failed_login_attempts", "locked_until"])
        LoginHistory.objects.create(**history, successful=True)
        if user.two_factor_enabled:
            return {
                "requires_2fa": True,
                "challenge": create_two_factor_challenge(user, request, "password"),
                "user": UserSerializer(user).data,
            }
        return {**issue_token_pair(user, request, "password"), "user": UserSerializer(user).data}


class SecureTokenRefreshSerializer(TokenRefreshSerializer):
    @transaction.atomic
    def validate(self, attrs):
        try:
            old = RefreshToken(attrs["refresh"])
            user = User.objects.get(pk=old["user_id"])
        except (TokenError, User.DoesNotExist, KeyError) as exc:
            raise AuthenticationFailed("Refresh token is invalid.", code="token_not_valid") from exc
        old_hash = hash_value(str(old["jti"]))
        session = LoginSession.objects.select_for_update().filter(
            user=user, refresh_jti_hash=old_hash, revoked_at__isnull=True,
        ).first()
        if not session or session.expires_at <= timezone.now():
            raise AuthenticationFailed("This session has ended.", code="session_revoked")
        if not user.is_active or user.account_status in {User.AccountStatus.SUSPENDED, User.AccountStatus.DELETED, User.AccountStatus.REJECTED}:
            raise AuthenticationFailed("This account cannot refresh its session.", code="account_unavailable")
        if old.get("sid") != str(session.pk):
            raise AuthenticationFailed("This session has ended.", code="session_revoked")
        data = super().validate(attrs)
        if "refresh" in data:
            new_refresh = RefreshToken(data["refresh"])
            agent = self.context["request"].META.get("HTTP_USER_AGENT", "")[:500]
            session.refresh_jti_hash = hash_value(str(new_refresh["jti"]))
            session.ip_address = client_ip(self.context["request"])
            session.user_agent = agent
            session.expires_at = datetime.fromtimestamp(int(new_refresh["exp"]), tz=dt_timezone.utc)
            session.last_seen_at = timezone.now()
            session.save(update_fields=[
                "refresh_jti_hash", "ip_address", "user_agent", "expires_at", "last_seen_at", "updated_at",
            ])
        return data
