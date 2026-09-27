from django.utils import timezone
from rest_framework.permissions import BasePermission


def user_role_codes(user) -> set[str]:
    if not user or not user.is_authenticated:
        return set()
    return set(user.role_links.filter(is_active=True).values_list("role__code", flat=True))


def user_permission_codes(user) -> set[str]:
    if not user or not user.is_authenticated:
        return set()
    if user.is_superuser:
        return {"*"}
    links = user.role_links.filter(is_active=True).filter(
        models.Q(expires_at__isnull=True) | models.Q(expires_at__gt=timezone.now())
    )
    return set(links.values_list("role__permission_links__permission__code", flat=True))


# Import kept below to make the public helper easy to inspect in schema tooling.
from django.db import models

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
        if not required:
            return False
        codes = user_permission_codes(request.user)
        return "*" in codes or required in codes
