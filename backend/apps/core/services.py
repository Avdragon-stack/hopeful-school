from datetime import date
from typing import Any
from django.conf import settings
from django.forms.models import model_to_dict
from .models import AuditLog


def client_ip(request) -> str | None:
    """Return a client address without trusting arbitrary forwarding headers."""

    proxy_count = int(settings.REST_FRAMEWORK.get("NUM_PROXIES", 0) or 0)
    forwarded = [item.strip() for item in request.META.get("HTTP_X_FORWARDED_FOR", "").split(",") if item.strip()]
    if proxy_count > 0 and len(forwarded) >= proxy_count:
        return forwarded[-proxy_count]
    return request.META.get("REMOTE_ADDR") or None


AUDIT_STATE_FIELDS = {
    "account_status", "status", "is_active", "is_current", "is_published", "is_pinned",
    "is_primary", "is_mandatory", "is_confidential", "two_factor_enabled", "onboarding_step",
    "method", "provider", "currency", "amount", "subtotal", "discount_total", "penalty_total",
    "total", "paid_total", "balance", "remaining_balance", "failure_code", "outcome",
    "decision", "document_type", "malware_scan_status", "liveness_result", "expires_at",
    "due_date", "completed_at", "confirmed_at", "approved_at", "reviewed_at", "returned_at",
}


def serializable_snapshot(instance) -> dict[str, Any]:
    """Keep audit state useful without copying personal records or provider payloads."""

    data = model_to_dict(instance)
    snapshot = {}
    for key, value in data.items():
        if str(key) not in AUDIT_STATE_FIELDS:
            continue
        snapshot[str(key)] = str(value) if not isinstance(value, (str, int, float, bool, type(None))) else value
    return snapshot


def record_audit(request, action: str, instance, before: dict | None = None, resource_id: str | None = None) -> None:
    AuditLog.objects.create(
        actor=request.user if request.user.is_authenticated else None,
        action=action,
        resource_type=instance._meta.label_lower,
        resource_id=resource_id or str(instance.pk or ""),
        before=before or {}, after=serializable_snapshot(instance),
        ip_address=client_ip(request),
        user_agent=request.META.get("HTTP_USER_AGENT", "")[:500],
        request_id=getattr(request, "request_id", ""),
    )


class EthiopianCalendarService:
    """Deterministic Gregorian/Ethiopian conversion without changing stored dates."""

    @staticmethod
    def gregorian_to_ethiopian(value: date) -> tuple[int, int, int]:
        # Convert through Julian day number. Valid for the modern school-calendar range.
        a = (14 - value.month) // 12
        y = value.year + 4800 - a
        m = value.month + 12 * a - 3
        jdn = value.day + (153 * m + 2) // 5 + 365 * y + y // 4 - y // 100 + y // 400 - 32045
        r = (jdn - 1723856) % 1461
        n = r % 365 + 365 * (r // 1460)
        year = 4 * ((jdn - 1723856) // 1461) + r // 365 - r // 1460
        month = n // 30 + 1
        day = n % 30 + 1
        return year, month, day
