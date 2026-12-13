from django.db import migrations


MODULES = [
    ("student_management", "Student Management", "የተማሪ አስተዳደር"),
    ("online_admission", "Online Admission", "የመስመር ላይ ምዝገባ"),
    ("teacher_management", "Teacher Management", "የመምህራን አስተዳደር"),
    ("parent_portal", "Parent Portal", "የወላጅ መግቢያ"),
    ("attendance", "Attendance", "መገኘት"),
    ("examination", "Examination", "ፈተና"),
    ("assignment", "Assignment", "የቤት ስራ"),
    ("results_publishing", "Results Publishing", "ውጤት ማተም"),
    ("timetable", "Timetable", "መርሐ ግብር"),
    ("finance", "Finance", "ፋይናንስ"),
    ("online_payments", "Online Payments", "የመስመር ላይ ክፍያ"),
    ("notifications", "Notifications", "ማሳወቂያዎች"),
    ("reports", "Reports", "ሪፖርቶች"),
    ("student_id_generation", "Student ID Generation", "የተማሪ መታወቂያ ማመንጨት"),
    ("document_management", "Document Management", "የሰነድ አስተዳደር"),
    ("academic_configuration", "Academic Configuration", "የትምህርት ቅንብር"),
    ("communications", "Communications", "ግንኙነት"),
    ("library", "Library", "ቤተ መጻሕፍት"),
    ("transport", "Transport", "ትራንስፖርት"),
    ("inventory", "Inventory", "ንብረት"),
    ("user_management", "User and Role Management", "የተጠቃሚና ሚና አስተዳደር"),
]


def seed_control_center(apps, schema_editor):
    SystemConfiguration = apps.get_model("core", "SystemConfiguration")
    SystemModule = apps.get_model("core", "SystemModule")
    AccessPermission = apps.get_model("accounts", "AccessPermission")
    Role = apps.get_model("accounts", "Role")
    RolePermission = apps.get_model("accounts", "RolePermission")

    SystemConfiguration.objects.get_or_create()
    for code, name_en, name_am in MODULES:
        SystemModule.objects.update_or_create(
            code=code,
            defaults={"name_en": name_en, "name_am": name_am, "state": "active"},
        )

    levels = {
        "super-administrator": 1, "school-owner": 1, "admin": 2,
        "principal": 3, "vice-principal": 3, "registrar": 3,
        "academic-director": 3, "department-head": 3, "accountant": 3,
        "cashier": 3, "librarian": 3, "counselor": 3, "receptionist": 3,
        "security-staff": 3,
    }
    for role in Role.objects.all():
        role.authority_level = levels.get(role.code, 4)
        role.save(update_fields=["authority_level"])

    assignments = {
        "modules.manage": ["super-administrator", "school-owner", "admin"],
        "security.view": ["super-administrator", "school-owner", "admin", "principal"],
        "admissions.enroll": ["super-administrator", "school-owner", "admin", "principal", "registrar"],
    }
    for code, role_codes in assignments.items():
        permission, _ = AccessPermission.objects.get_or_create(
            code=code,
            defaults={"name": code.replace(".", " ").title(), "module": code.split(".")[0]},
        )
        for role in Role.objects.filter(code__in=role_codes):
            RolePermission.objects.get_or_create(role=role, permission=permission)

    for code in ("roles.assign", "accounts.approve"):
        permission = AccessPermission.objects.filter(code=code).first()
        if permission:
            RolePermission.objects.filter(permission=permission).exclude(
                role__code__in=["super-administrator", "school-owner", "admin"],
            ).delete()


def reverse_seed(apps, schema_editor):
    # Operational state and permissions are intentionally retained on rollback.
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0004_role_authority_level"),
        ("core", "0004_systemconfiguration_systemmodule_securityevent"),
    ]
    operations = [migrations.RunPython(seed_control_center, reverse_seed)]
