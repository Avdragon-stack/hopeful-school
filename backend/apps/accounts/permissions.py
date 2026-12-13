from django.conf import settings
from django.db import models
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import BasePermission

from apps.core.module_control import ensure_module_available


def _active_role_links(user):
    return user.role_links.filter(is_active=True).filter(
        models.Q(expires_at__isnull=True) | models.Q(expires_at__gt=timezone.now())
    )


def user_role_codes(user) -> set[str]:
    if not user or not user.is_authenticated:
        return set()
    return set(_active_role_links(user).values_list("role__code", flat=True))


def user_authority_level(user) -> int:
    if not user or not user.is_authenticated:
        return 99
    if user.is_superuser:
        return 0
    levels = list(_active_role_links(user).values_list("role__authority_level", flat=True))
    level = min(levels, default=99)
    # Preserve custom administrator roles created before authority levels existed:
    # explicit administrator permissions imply Level 2, never owner authority.
    permission_codes = set(_active_role_links(user).values_list(
        "role__permission_links__permission__code", flat=True,
    ))
    if permission_codes & {"roles.assign", "accounts.approve", "modules.manage"}:
        level = min(level, 2)
    return level


def can_manage_role(user, role) -> bool:
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser or user_role_codes(user) & {"super-administrator", "school-owner"}:
        return True
    # System administrators, including legacy custom roles with explicit role
    # assignment authority, can manage only lower-authority roles.
    administrator = "admin" in user_role_codes(user) or "roles.assign" in user_permission_codes(user)
    return administrator and user_authority_level(user) < role.authority_level


def user_permission_codes(user) -> set[str]:
    if not user or not user.is_authenticated:
        return set()
    if user.is_superuser:
        return {"*"}
    links = _active_role_links(user)
    return set(links.values_list("role__permission_links__permission__code", flat=True))


class HasAccessPermission(BasePermission):
    message = "You do not have permission to perform this action."

    action_suffix = {"list": "view", "retrieve": "view", "create": "create", "update": "update", "partial_update": "update", "destroy": "delete"}

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if not request.user.can_access_main_portal():
            self.message = "Complete account activation before accessing this resource."
            return False
        required = getattr(view, "permission_code", None)
        if not required:
            module = getattr(view, "permission_module", None)
            suffix = self.action_suffix.get(getattr(view, "action", ""), "view")
            required = f"{module}.{suffix}" if module else None
        alternatives = tuple(getattr(view, "permission_codes_any", ()))
        if not required and not alternatives:
            return False
        codes = user_permission_codes(request.user)
        candidates = tuple(code for code in (required, *alternatives) if code)
        effective_permission = required or candidates[0]
        if "*" not in codes:
            matches = [code for code in candidates if code in codes]
            if not matches:
                return False
            effective_permission = matches[0]
        privileged = request.user.is_superuser or user_authority_level(request.user) <= 3
        mfa_exempt = effective_permission in {"dashboard.view", "search.use", "notifications.view", "idcards.view_self"}
        if settings.REQUIRE_PRIVILEGED_MFA and privileged and not mfa_exempt and not request.user.two_factor_enabled:
            raise PermissionDenied("Privileged accounts must enroll in multi-factor authentication first.", code="mfa_enrollment_required")
        if not getattr(view, "skip_module_control", False):
            language = "am" if request.headers.get("Accept-Language", "").lower().startswith("am") else "en"
            ensure_module_available(user=request.user, permission_code=effective_permission, language=language)
        return True
