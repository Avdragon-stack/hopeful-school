from dataclasses import dataclass

from django.db import models
from django.utils import timezone
from rest_framework.exceptions import APIException, PermissionDenied

from .models import SecurityEvent, SystemConfiguration, SystemModule


@dataclass(frozen=True)
class ModuleDefinition:
    code: str
    name_en: str
    name_am: str


MODULE_DEFINITIONS = (
    ModuleDefinition("student_management", "Student Management", "የተማሪ አስተዳደር"),
    ModuleDefinition("online_admission", "Online Admission", "የመስመር ላይ ምዝገባ"),
    ModuleDefinition("teacher_management", "Teacher Management", "የመምህራን አስተዳደር"),
    ModuleDefinition("parent_portal", "Parent Portal", "የወላጅ መግቢያ"),
    ModuleDefinition("attendance", "Attendance", "መገኘት"),
    ModuleDefinition("examination", "Examination", "ፈተና"),
    ModuleDefinition("assignment", "Assignment", "የቤት ስራ"),
    ModuleDefinition("results_publishing", "Results Publishing", "ውጤት ማተም"),
    ModuleDefinition("timetable", "Timetable", "መርሐ ግብር"),
    ModuleDefinition("finance", "Finance", "ፋይናንስ"),
    ModuleDefinition("online_payments", "Online Payments", "የመስመር ላይ ክፍያ"),
    ModuleDefinition("notifications", "Notifications", "ማሳወቂያዎች"),
    ModuleDefinition("reports", "Reports", "ሪፖርቶች"),
    ModuleDefinition("student_id_generation", "Student ID Generation", "የተማሪ መታወቂያ ማመንጨት"),
    ModuleDefinition("document_management", "Document Management", "የሰነድ አስተዳደር"),
    ModuleDefinition("academic_configuration", "Academic Configuration", "የትምህርት ቅንብር"),
    ModuleDefinition("communications", "Communications", "ግንኙነት"),
    ModuleDefinition("library", "Library", "ቤተ መጻሕፍት"),
    ModuleDefinition("transport", "Transport", "ትራንስፖርት"),
    ModuleDefinition("inventory", "Inventory", "ንብረት"),
    ModuleDefinition("user_management", "User and Role Management", "የተጠቃሚና ሚና አስተዳደር"),
)

PERMISSION_MODULE_MAP = {
    "students": "student_management",
    "admissions": "online_admission",
    "staff": "teacher_management",
    "attendance": "attendance",
    "exams": "examination",
    "grades": "results_publishing",
    "assignments": "assignment",
    "timetable": "timetable",
    "fees": "finance",
    "payments": "finance",
    "notifications": "notifications",
    "reports": "reports",
    "identity": "student_id_generation",
    "photos": "student_id_generation",
    "idcards": "student_id_generation",
    "consents": "student_id_generation",
    "documents": "document_management",
    "academics": "academic_configuration",
    "announcements": "communications",
    "events": "communications",
    "library": "library",
    "transport": "transport",
    "inventory": "inventory",
    "accounts": "user_management",
    "roles": "user_management",
    "users": "user_management",
}


class ModuleMaintenance(APIException):
    status_code = 503
    default_code = "module_maintenance"
    default_detail = "This module is temporarily under maintenance."


class PlatformMaintenance(APIException):
    status_code = 503
    default_code = "platform_maintenance"
    default_detail = "The school platform is temporarily under maintenance."


def _valid_roles(user):
    return user.role_links.filter(is_active=True).filter(
        models.Q(expires_at__isnull=True) | models.Q(expires_at__gt=timezone.now())
    )


def is_school_owner(user) -> bool:
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    return _valid_roles(user).filter(role__code__in=["super-administrator", "school-owner"]).exists()


def is_system_administrator(user) -> bool:
    if is_school_owner(user):
        return True
    return bool(user and user.is_authenticated and _valid_roles(user).filter(role__code="admin").exists())


def module_code_for_permission(permission_code: str | None) -> str | None:
    if not permission_code:
        return None
    if permission_code == "payments.initiate":
        return "online_payments"
    return PERMISSION_MODULE_MAP.get(permission_code.split(".", 1)[0])


def ensure_platform_available(*, user=None, language="en") -> None:
    configuration = SystemConfiguration.objects.first()
    if configuration and configuration.maintenance_mode and not is_school_owner(user):
        message = configuration.maintenance_message_am if language == "am" else configuration.maintenance_message_en
        raise PlatformMaintenance(message)


def ensure_module_available(*, user, permission_code: str | None, language="en") -> None:
    ensure_platform_available(user=user, language=language)
    if is_school_owner(user):
        return
    module_codes = []
    if user and user.is_authenticated and _valid_roles(user).filter(
        role__code="parent-guardian",
    ).exists():
        module_codes.append("parent_portal")
    permission_module = module_code_for_permission(permission_code)
    if permission_module:
        module_codes.append(permission_module)
    for module in SystemModule.objects.filter(code__in=set(module_codes)):
        if module.state == SystemModule.State.ACTIVE:
            continue
        if module.state == SystemModule.State.MAINTENANCE:
            message = module.maintenance_message_am if language == "am" else module.maintenance_message_en
            raise ModuleMaintenance(message or f"{module.name_en} is temporarily under maintenance.")
        if module.state == SystemModule.State.LOCKED:
            raise PermissionDenied("This feature is locked by the School Owner.", code="module_locked")
        raise PermissionDenied("This feature is currently inactive.", code="module_inactive")


def set_module_state(*, module: SystemModule, state: str, actor, request=None) -> SystemModule:
    owner = is_school_owner(actor)
    administrator = is_system_administrator(actor)
    if not administrator:
        raise PermissionDenied("System module administration is required.")
    if module.state == SystemModule.State.LOCKED and not owner:
        raise PermissionDenied("Only the School Owner can unlock this module.", code="owner_lock")
    if state == SystemModule.State.LOCKED and not owner:
        raise PermissionDenied("Only the School Owner can lock a module.", code="owner_lock")
    if state not in SystemModule.State.values:
        raise PermissionDenied("Unsupported module state.")

    previous = module.state
    if state == SystemModule.State.LOCKED:
        if previous != SystemModule.State.LOCKED:
            module.state_before_lock = previous
        module.locked_by = actor
        module.locked_at = timezone.now()
    elif previous == SystemModule.State.LOCKED:
        module.locked_by = None
        module.locked_at = None
    module.state = state
    module.changed_by = actor
    module.save(update_fields=[
        "state", "state_before_lock", "changed_by", "locked_by", "locked_at", "updated_at",
    ])
    SecurityEvent.objects.create(
        event_type="system_module_state_changed",
        severity=SecurityEvent.Severity.WARNING if state == SystemModule.State.LOCKED else SecurityEvent.Severity.INFO,
        actor=actor,
        target_type="core.systemmodule",
        target_id=str(module.pk),
        details={"module": module.code, "from": previous, "to": state},
        ip_address=getattr(request, "META", {}).get("REMOTE_ADDR") if request else None,
        request_id=getattr(request, "request_id", "") if request else "",
    )
    return module
