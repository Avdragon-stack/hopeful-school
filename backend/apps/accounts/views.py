import secrets

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import generics, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken, TokenError
from rest_framework_simplejwt.views import TokenRefreshView

from apps.core.models import IntegrationEvent, SecurityEvent
from apps.core.services import record_audit
from .models import AccessPermission, LoginSession, Role, RolePermission, RoleRequest, User, UserRole, VerificationToken
from .permissions import HasAccessPermission, can_manage_role, user_authority_level, user_permission_codes, user_role_codes
from .serializers import (
    AccessPermissionSerializer, AccountActionSerializer, EmailRequestSerializer, EmailTokenSerializer,
    GoogleCompleteSerializer, LoginSerializer, LogoutRequestSerializer, OnboardingProfileSerializer,
    PasswordResetConfirmSerializer, RoleAdminSerializer, RolePermissionsUpdateSerializer,
    RoleRequestSerializer, RoleReviewSerializer, SecureTokenRefreshSerializer, SessionSerializer,
    SignupSerializer, TwoFactorCodeSerializer, TwoFactorLoginSerializer, UserRoleAssignmentSerializer,
    UserSerializer,
)
from .services import (
    begin_two_factor_setup, confirm_two_factor_setup, consume_verification_token,
    create_two_factor_challenge, create_verification_token, exchange_google_code, hash_value,
    issue_token_pair, resolve_google_user, revoke_all_sessions, revoke_refresh_token,
    send_password_reset_email, send_verification_email, verify_two_factor_challenge,
)


def _security_event(request, event_type: str, target, details=None, severity=SecurityEvent.Severity.WARNING):
    SecurityEvent.objects.create(
        event_type=event_type,
        severity=severity,
        actor=request.user,
        target_type=f"{target._meta.app_label}.{target._meta.model_name}",
        target_id=str(target.pk),
        details=details or {},
        ip_address=request.META.get("REMOTE_ADDR"),
        request_id=getattr(request, "request_id", ""),
    )


def _record_delivery_failure(kind: str, user: User, exc: Exception) -> None:
    IntegrationEvent.objects.create(
        kind=IntegrationEvent.Kind.EMAIL, provider="django-email",
        idempotency_key=f"{kind}-{user.id}-{secrets.token_hex(8)}", status="failed",
        request_payload={"template": kind, "recipient_user_id": str(user.id)},
        error_code=exc.__class__.__name__, response_payload={"message": str(exc)[:250]}, attempts=1,
    )


def _notify_approvers(title: str, message: str, action_url: str) -> None:
    from apps.communications.models import Notification
    approvers = User.objects.filter(
        Q(is_superuser=True) | Q(role_links__is_active=True, role_links__role__permission_links__permission__code="accounts.approve"),
        is_active=True, account_status=User.AccountStatus.ACTIVE,
    ).distinct()
    Notification.objects.bulk_create([
        Notification(recipient=user, notification_type="account_approval", title=title, message=message, action_url=action_url)
        for user in approvers
    ])


class LoginView(generics.GenericAPIView):
    serializer_class = LoginSerializer
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(serializer.validated_data)


class RefreshView(TokenRefreshView):
    serializer_class = SecureTokenRefreshSerializer
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"


class SignupView(generics.GenericAPIView):
    serializer_class = SignupSerializer
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "signup"

    @transaction.atomic
    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        raw = create_verification_token(user, VerificationToken.Purpose.EMAIL, 24 * 60)
        delivery = "sent"
        try:
            send_verification_email(user, raw)
        except Exception as exc:
            delivery = "pending_retry"
            _record_delivery_failure("email_verification", user, exc)
        record_audit(request, "account.register", user)
        _notify_approvers("New account registration", f"{user.get_full_name()} registered and must complete verification.", "/approvals")
        return Response({"message": "Account created. Check your email to verify it.", "email_delivery": delivery}, status=status.HTTP_201_CREATED)


class VerifyEmailView(generics.GenericAPIView):
    serializer_class = EmailTokenSerializer
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "verification"

    @transaction.atomic
    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = consume_verification_token(serializer.validated_data["token"], VerificationToken.Purpose.EMAIL)
        if not user.email_verified_at:
            user.email_verified_at = timezone.now()
            if user.account_status == User.AccountStatus.PENDING_EMAIL:
                user.account_status = User.AccountStatus.ONBOARDING
            user.save(update_fields=["email_verified_at", "account_status"])
        record_audit(request, "account.email.verify", user)
        return Response({"message": "Email verified. You can sign in and continue onboarding."})


class ResendVerificationView(generics.GenericAPIView):
    serializer_class = EmailRequestSerializer
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "verification"

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = User.objects.filter(email__iexact=serializer.validated_data["email"], email_verified_at__isnull=True).first()
        if user:
            raw = create_verification_token(user, VerificationToken.Purpose.EMAIL, 24 * 60)
            try:
                send_verification_email(user, raw)
            except Exception as exc:
                _record_delivery_failure("email_verification", user, exc)
        return Response({"message": "If an unverified account exists, a new verification email has been sent."})


class PasswordResetRequestView(generics.GenericAPIView):
    serializer_class = EmailRequestSerializer
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_reset"

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = User.objects.filter(email__iexact=serializer.validated_data["email"], email_verified_at__isnull=False, is_active=True).first()
        if user and user.account_status not in {User.AccountStatus.DELETED, User.AccountStatus.REJECTED}:
            raw = create_verification_token(user, VerificationToken.Purpose.PASSWORD_RESET, 30)
            try:
                send_password_reset_email(user, raw)
            except Exception as exc:
                _record_delivery_failure("password_reset", user, exc)
        return Response({"message": "If the account exists, a password reset email has been sent."})


class PasswordResetConfirmView(generics.GenericAPIView):
    serializer_class = PasswordResetConfirmSerializer
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_reset"

    @transaction.atomic
    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = consume_verification_token(serializer.validated_data["token"], VerificationToken.Purpose.PASSWORD_RESET)
        user.set_password(serializer.validated_data["password"])
        user.failed_login_attempts = 0
        user.locked_until = None
        user.save(update_fields=["password", "failed_login_attempts", "locked_until"])
        revoke_all_sessions(user, "password_reset")
        record_audit(request, "account.password.reset", user)
        return Response({"message": "Password reset. Sign in with your new password."})


class MeView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(responses=UserSerializer)
    def get(self, request):
        return Response(UserSerializer(request.user).data)


class OnboardingProfileView(generics.GenericAPIView):
    serializer_class = OnboardingProfileSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)

    @transaction.atomic
    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        _, role_request = serializer.save()
        record_audit(request, "account.onboarding.submit", request.user)
        _notify_approvers(
            "Account awaiting approval",
            f"{request.user.get_full_name()} requested the {role_request.role.name} role.",
            "/approvals",
        )
        return Response(UserSerializer(request.user).data)


class LogoutView(generics.GenericAPIView):
    serializer_class = LogoutRequestSerializer
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(request=LogoutRequestSerializer, responses={204: None})
    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            revoke_refresh_token(serializer.validated_data["refresh"], "logout")
        except TokenError:
            raise ValidationError({"refresh": "Token is invalid or expired."})
        return Response(status=status.HTTP_204_NO_CONTENT)


class LogoutAllView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(request=None, responses={200: OpenApiTypes.OBJECT})
    def post(self, request):
        count = revoke_all_sessions(request.user, "logout_all")
        record_audit(request, "account.sessions.revoke_all", request.user)
        return Response({"revoked_sessions": count})


class SessionViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = LoginSession.objects.none()
    serializer_class = SessionSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False) or not self.request.user.is_authenticated:
            return LoginSession.objects.none()
        return LoginSession.objects.filter(user=self.request.user)

    def get_serializer_context(self):
        context = super().get_serializer_context()
        raw = self.request.data.get("refresh") if isinstance(self.request.data, dict) else None
        if raw:
            try:
                context["current_jti_hash"] = hash_value(str(RefreshToken(raw)["jti"]))
            except TokenError:
                pass
        return context

    @action(detail=True, methods=["post"])
    def revoke(self, request, pk=None):
        session = self.get_object()
        session.revoked_at = timezone.now()
        session.revoke_reason = "user_revoked"
        session.save(update_fields=["revoked_at", "revoke_reason", "updated_at"])
        outstanding = OutstandingToken.objects.filter(user=request.user).filter(jti__isnull=False)
        for token in outstanding:
            if hash_value(token.jti) == session.refresh_jti_hash:
                BlacklistedToken.objects.get_or_create(token=token)
                break
        record_audit(request, "account.session.revoke", session)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AccessPermissionViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = AccessPermission.objects.all().order_by("module", "code")
    serializer_class = AccessPermissionSerializer
    permission_classes = [HasAccessPermission]
    permission_code = "roles.assign"
    skip_module_control = True
    filterset_fields = ("module",)
    search_fields = ("code", "name")


class RoleAdminViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Role.objects.prefetch_related("permission_links__permission").order_by("authority_level", "name")
    serializer_class = RoleAdminSerializer
    permission_classes = [HasAccessPermission]
    permission_code = "roles.assign"
    skip_module_control = True
    filterset_fields = ("authority_level", "is_protected", "is_self_requestable")
    search_fields = ("code", "name")

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def set_permissions(self, request, pk=None):
        role = Role.objects.select_for_update().get(pk=pk)
        if not can_manage_role(request.user, role):
            raise PermissionDenied("You cannot change permissions for a role at this authority level.")
        payload = RolePermissionsUpdateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        requested_codes = set(payload.validated_data["permission_codes"])
        mandatory_owner_codes = {"modules.manage", "roles.assign", "accounts.approve", "security.view"}
        if role.authority_level == 1 and not mandatory_owner_codes.issubset(requested_codes):
            raise PermissionDenied("Level 1 owner roles must retain all mandatory control permissions.")
        permissions = list(AccessPermission.objects.filter(code__in=requested_codes))
        if role.authority_level > 1 and any(permission.code == "modules.manage" for permission in permissions):
            if role.code != "admin":
                raise PermissionDenied("Module administration may be granted only to the System Administrator role.")
        RolePermission.objects.filter(role=role).exclude(permission__in=permissions).delete()
        for permission in permissions:
            RolePermission.objects.get_or_create(role=role, permission=permission)
        _security_event(
            request, "role_permissions_changed", role,
            details={"permission_count": len(permissions), "authority_level": role.authority_level},
        )
        record_audit(request, "role.permissions.update", role)
        return Response(self.get_serializer(role).data)


class RoleRequestAdminViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = RoleRequest.objects.select_related("user", "user__account_profile", "role", "reviewed_by")
    serializer_class = RoleRequestSerializer
    permission_classes = [HasAccessPermission]
    permission_code = "accounts.approve"
    filterset_fields = ("status", "role")
    search_fields = ("user__email", "user__first_name", "user__last_name")

    @action(detail=True, methods=["post"], permission_code="roles.assign")
    @transaction.atomic
    def approve(self, request, pk=None):
        codes = user_permission_codes(request.user)
        if "*" not in codes and "roles.assign" not in codes:
            raise PermissionDenied("Role assignment permission is required.")
        role_request = RoleRequest.objects.select_for_update().select_related("user", "role").get(pk=pk)
        payload = RoleReviewSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        if role_request.status != RoleRequest.Status.PENDING:
            raise ValidationError("This role request has already been reviewed.")
        if not can_manage_role(request.user, role_request.role):
            raise PermissionDenied("You cannot approve a role at this authority level.")
        if role_request.role.is_protected or not role_request.role.is_self_requestable:
            raise PermissionDenied("This role cannot be approved through self-service registration.")
        UserRole.objects.update_or_create(
            user=role_request.user, role=role_request.role,
            defaults={"is_active": True, "assigned_by": request.user, "expires_at": None},
        )
        role_request.status = RoleRequest.Status.APPROVED
        role_request.reviewed_by = request.user
        role_request.reviewed_at = timezone.now()
        role_request.review_reason = payload.validated_data.get("reason", "")
        role_request.save(update_fields=["status", "reviewed_by", "reviewed_at", "review_reason", "updated_at"])
        user = role_request.user
        user.account_status = User.AccountStatus.APPROVED  # Phase 3 live-photo approval promotes to ACTIVE.
        user.approved_at = timezone.now()
        user.approved_by = request.user
        user.save(update_fields=["account_status", "approved_at", "approved_by"])
        record_audit(request, "account.role.approve", role_request)
        return Response(self.get_serializer(role_request).data)

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def reject(self, request, pk=None):
        role_request = RoleRequest.objects.select_for_update().select_related("user", "role").get(pk=pk)
        payload = RoleReviewSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        reason = payload.validated_data.get("reason", "").strip()
        if not reason:
            raise ValidationError({"reason": "A rejection reason is required."})
        if role_request.status != RoleRequest.Status.PENDING:
            raise ValidationError("This role request has already been reviewed.")
        if not can_manage_role(request.user, role_request.role):
            raise PermissionDenied("You cannot review a role at this authority level.")
        if role_request.role.is_protected or not role_request.role.is_self_requestable:
            raise PermissionDenied("This role cannot be reviewed through self-service registration.")
        role_request.status = RoleRequest.Status.REJECTED
        role_request.reviewed_by = request.user
        role_request.reviewed_at = timezone.now()
        role_request.review_reason = reason
        role_request.save(update_fields=["status", "reviewed_by", "reviewed_at", "review_reason", "updated_at"])
        role_request.user.account_status = User.AccountStatus.REJECTED
        role_request.user.save(update_fields=["account_status"])
        revoke_all_sessions(role_request.user, "account_rejected")
        record_audit(request, "account.role.reject", role_request)
        return Response(self.get_serializer(role_request).data)


class AccountAdminViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = User.objects.select_related("account_profile", "approved_by", "suspended_by").prefetch_related("role_links__role")
    serializer_class = UserSerializer
    permission_classes = [HasAccessPermission]
    permission_code = "accounts.approve"
    filterset_fields = ("account_status", "is_active")
    search_fields = ("email", "first_name", "last_name", "phone")

    @action(detail=True, methods=["post"], permission_code="roles.assign")
    @transaction.atomic
    def assign_role(self, request, pk=None):
        target = User.objects.select_for_update().get(pk=pk)
        if target == request.user:
            raise PermissionDenied("You cannot assign a role to yourself.")
        payload = UserRoleAssignmentSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        role = Role.objects.get(code=payload.validated_data["role_code"])
        if not can_manage_role(request.user, role):
            raise PermissionDenied("You cannot assign a role at this authority level.")
        link, _ = UserRole.objects.update_or_create(
            user=target, role=role,
            defaults={
                "is_active": True, "assigned_by": request.user,
                "expires_at": payload.validated_data.get("expires_at"),
            },
        )
        _security_event(
            request, "account_role_assigned", target,
            details={"role": role.code, "authority_level": role.authority_level},
        )
        record_audit(request, "account.role.assign", link)
        return Response(self.get_serializer(target).data)

    @action(detail=True, methods=["post"], permission_code="roles.assign")
    @transaction.atomic
    def remove_role(self, request, pk=None):
        target = User.objects.select_for_update().get(pk=pk)
        if target == request.user:
            raise PermissionDenied("You cannot remove your own role.")
        payload = UserRoleAssignmentSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        role = Role.objects.get(code=payload.validated_data["role_code"])
        if not can_manage_role(request.user, role):
            raise PermissionDenied("You cannot remove a role at this authority level.")
        link = UserRole.objects.filter(user=target, role=role, is_active=True).first()
        if not link:
            raise ValidationError("This account does not have the selected active role.")
        link.is_active = False
        link.save(update_fields=["is_active", "updated_at"])
        revoke_all_sessions(target, "role_removed")
        _security_event(
            request, "account_role_removed", target,
            details={"role": role.code, "authority_level": role.authority_level},
        )
        record_audit(request, "account.role.remove", link)
        return Response(self.get_serializer(target).data)

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def suspend(self, request, pk=None):
        target = User.objects.select_for_update().get(pk=pk)
        payload = AccountActionSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        if target == request.user or target.is_superuser or user_authority_level(request.user) >= user_authority_level(target):
            raise PermissionDenied("This account cannot be suspended by your authority level.")
        if target.account_status != User.AccountStatus.SUSPENDED:
            target.status_before_suspension = target.account_status
        target.account_status = User.AccountStatus.SUSPENDED
        target.suspended_at = timezone.now()
        target.suspended_by = request.user
        target.suspension_reason = payload.validated_data["reason"]
        target.save(update_fields=["status_before_suspension", "account_status", "suspended_at", "suspended_by", "suspension_reason"])
        revoke_all_sessions(target, "account_suspended")
        record_audit(request, "account.suspend", target)
        return Response(self.get_serializer(target).data)

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def reactivate(self, request, pk=None):
        target = User.objects.select_for_update().get(pk=pk)
        if target == request.user or target.is_superuser or user_authority_level(request.user) >= user_authority_level(target):
            raise PermissionDenied("This account cannot be reactivated by your authority level.")
        if target.account_status != User.AccountStatus.SUSPENDED:
            raise ValidationError("The account is not suspended.")
        previous = target.status_before_suspension
        target.account_status = previous if previous in User.AccountStatus.values and previous != User.AccountStatus.SUSPENDED else User.AccountStatus.APPROVED
        target.status_before_suspension = ""
        target.suspended_at = None
        target.suspended_by = None
        target.suspension_reason = ""
        target.save(update_fields=["account_status", "status_before_suspension", "suspended_at", "suspended_by", "suspension_reason"])
        record_audit(request, "account.reactivate", target)
        return Response(self.get_serializer(target).data)


class TwoFactorSetupView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(request=None, responses={200: OpenApiTypes.OBJECT})
    def post(self, request):
        if not request.user.can_access_main_portal():
            raise PermissionDenied("Complete account activation before enabling two-factor authentication.")
        roles = user_role_codes(request.user)
        if not request.user.is_superuser and not roles & {"admin", "teacher", "super-administrator"}:
            raise PermissionDenied("Two-factor setup is available to administrators and teachers.")
        secret, uri = begin_two_factor_setup(request.user)
        return Response({"secret": secret, "provisioning_uri": uri})


class TwoFactorConfirmView(generics.GenericAPIView):
    serializer_class = TwoFactorCodeSerializer
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        recovery_codes = confirm_two_factor_setup(request.user, serializer.validated_data["code"])
        record_audit(request, "account.two_factor.enable", request.user)
        revoke_all_sessions(request.user, "mfa_enabled_reauthentication_required")
        return Response({"recovery_codes": recovery_codes, "reauthentication_required": True})


class TwoFactorLoginView(generics.GenericAPIView):
    serializer_class = TwoFactorLoginSerializer
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user, provider = verify_two_factor_challenge(
            serializer.validated_data["challenge"], serializer.validated_data["code"], request,
        )
        return Response({**issue_token_pair(user, request, provider), "user": UserSerializer(user).data})


class GoogleCompleteView(generics.GenericAPIView):
    serializer_class = GoogleCompleteSerializer
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "oauth"

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        claims = exchange_google_code(
            code=serializer.validated_data["code"], code_verifier=serializer.validated_data["code_verifier"],
            redirect_uri=serializer.validated_data["redirect_uri"], expected_nonce=serializer.validated_data["nonce"],
        )
        user = resolve_google_user(claims)
        if user.account_status in {User.AccountStatus.SUSPENDED, User.AccountStatus.DELETED, User.AccountStatus.REJECTED}:
            raise PermissionDenied("This account cannot sign in.")
        LoginHistory.objects.create(
            user=user, email_attempted=user.email, successful=True, ip_address=request.META.get("REMOTE_ADDR"),
            user_agent=request.META.get("HTTP_USER_AGENT", "")[:500],
        )
        if user.two_factor_enabled:
            return Response({
                "requires_2fa": True, "challenge": create_two_factor_challenge(user, request, "google"),
                "user": UserSerializer(user).data,
            })
        return Response({**issue_token_pair(user, request, "google"), "user": UserSerializer(user).data})


# Imports used inside SessionViewSet are placed last to avoid obscuring the endpoint definitions.
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
