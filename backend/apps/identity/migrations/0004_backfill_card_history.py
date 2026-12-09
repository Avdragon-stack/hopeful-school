from django.db import migrations


def backfill_history(apps, schema_editor):
    DigitalID = apps.get_model("identity", "DigitalID")
    IDCardHistory = apps.get_model("identity", "IDCardHistory")
    for card in DigitalID.objects.all().iterator():
        IDCardHistory.objects.get_or_create(
            card=card,
            action="issued",
            defaults={"actor_id": card.issued_by_id, "reason": "Existing card registered during identity-history upgrade"},
        )


def retain_history(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [("identity", "0003_digitalid_last_printed_at_digitalid_print_count_and_more")]
    operations = [migrations.RunPython(backfill_history, retain_history)]
