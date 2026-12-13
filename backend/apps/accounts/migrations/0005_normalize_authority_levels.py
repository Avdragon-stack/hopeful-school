from django.db import migrations


LEVELS = {
    "super-administrator": 1,
    "school-owner": 1,
    "admin": 2,
    "principal": 3,
    "vice-principal": 3,
    "registrar": 3,
    "academic-director": 3,
    "department-head": 3,
    "accountant": 3,
    "cashier": 3,
    "librarian": 3,
    "counselor": 3,
    "receptionist": 3,
    "security-staff": 3,
}


def normalize_levels(apps, schema_editor):
    Role = apps.get_model("accounts", "Role")
    for role in Role.objects.all():
        level = LEVELS.get(role.code, 4)
        if role.authority_level != level:
            role.authority_level = level
            role.save(update_fields=["authority_level"])


def reverse_levels(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [("accounts", "0004_role_authority_level")]
    operations = [migrations.RunPython(normalize_levels, reverse_levels)]
