from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import (
    AccessPermission, AccountProfile, LoginHistory, LoginSession, OAuthIdentity, Role,
    RolePermission, RoleRequest, TwoFactorChallenge, TwoFactorMethod, User, UserRole,
    VerificationToken,
)

@admin.register(User)
class CustomUserAdmin(UserAdmin):
    ordering = ("email",)
    list_display = ("email", "first_name", "last_name", "is_active", "is_demo_account")
    fieldsets = UserAdmin.fieldsets + (("Hopeful Generation Academy", {"fields": (
        "phone", "preferred_language", "email_verified_at", "phone_verified_at", "two_factor_enabled",
        "locked_until", "is_demo_account", "account_status", "approved_at", "approved_by",
        "suspended_at", "suspended_by", "suspension_reason",
    )}),)

admin.site.register([
    Role, AccessPermission, RolePermission, UserRole, RoleRequest, AccountProfile,
    LoginHistory, LoginSession, OAuthIdentity, VerificationToken, TwoFactorMethod,
    TwoFactorChallenge,
])
