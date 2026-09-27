from django.db import migrations


def seed_consent_documents(apps, schema_editor):
    ConsentDocument = apps.get_model("identity", "ConsentDocument")
    texts = {
        "en": (
            "I confirm that I am the verified parent or legal guardian of this minor. I consent to live in-app camera capture, "
            "liveness verification by an approved provider, encrypted private storage, administrator review, and use of the approved "
            "photo on the minor's school digital ID and authorized gate verification. I understand that I may revoke future use by "
            "contacting the school, subject to lawful security and audit retention requirements."
        ),
        "am": (
            "የዚህ ታዳጊ የተረጋገጠ ወላጅ ወይም ሕጋዊ አሳዳጊ መሆኔን አረጋግጣለሁ። በመተግበሪያው ውስጥ የቀጥታ የካሜራ ምስል ለመነሳት፣ "
            "በተፈቀደ አቅራቢ የሕያውነት ማረጋገጫ ለማድረግ፣ በተመሰጠረ የግል ማከማቻ ለማስቀመጥ፣ በአስተዳዳሪ ለመገምገም እና በትምህርት ቤቱ "
            "ዲጂታል መታወቂያና በተፈቀደ የበር ማረጋገጫ ላይ ለመጠቀም ፈቃዴን እሰጣለሁ።"
        ),
    }
    import hashlib
    for language, body in texts.items():
        ConsentDocument.objects.get_or_create(
            version="hga-photo-v1", language=language, purpose="protected_photo",
            defaults={
                "title": "Protected photo and digital ID consent", "body": body,
                "text_hash": hashlib.sha256(body.strip().encode()).hexdigest(), "is_active": True,
            },
        )


class Migration(migrations.Migration):
    dependencies = [("identity", "0001_initial")]
    operations = [migrations.RunPython(seed_consent_documents, migrations.RunPython.noop)]
