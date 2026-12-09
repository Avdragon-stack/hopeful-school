import re
from django.db import migrations


OFFICIAL_ID = re.compile(r"^HGA-(\d{4})-(\d{2})$")


def backfill(apps, schema_editor):
    Student = apps.get_model("students", "Student")
    StudentIDCounter = apps.get_model("students", "StudentIDCounter")
    StudentIDHistory = apps.get_model("students", "StudentIDHistory")
    AdmissionApplication = apps.get_model("students", "AdmissionApplication")
    AdmissionConfiguration = apps.get_model("students", "AdmissionConfiguration")
    AdmissionDocumentRequirement = apps.get_model("students", "AdmissionDocumentRequirement")
    AdmissionGradeOption = apps.get_model("students", "AdmissionGradeOption")
    AcademicYear = apps.get_model("academics", "AcademicYear")
    GradeLevel = apps.get_model("academics", "GradeLevel")

    students = list(Student.objects.select_related("user").order_by("admission_date", "created_at"))
    used = {}
    for student in students:
        year = student.enrollment_year or student.admission_date.year
        student.enrollment_year = year
        if student.user_id:
            student.account_status = "active" if student.user.account_status == "active" else "photo_required"
        else:
            student.account_status = "not_applicable"
        student.save(update_fields=["enrollment_year", "account_status"])
        match = OFFICIAL_ID.match(student.student_id)
        if match and int(match.group(2)) == year % 100:
            used.setdefault(year, set()).add(int(match.group(1)))

    next_by_year = {year: max(numbers, default=0) for year, numbers in used.items()}
    for student in students:
        year = student.enrollment_year
        match = OFFICIAL_ID.match(student.student_id)
        if match and int(match.group(2)) == year % 100:
            sequence = int(match.group(1))
        else:
            sequence = next_by_year.get(year, 0) + 1
            while sequence in used.setdefault(year, set()):
                sequence += 1
            used[year].add(sequence)
            next_by_year[year] = sequence
        StudentIDHistory.objects.get_or_create(
            student=student,
            defaults={
                "generated_student_id": student.student_id,
                "enrollment_year": year,
                "sequence_number": sequence,
                "generated_by": None,
            },
        )

    for year, numbers in used.items():
        StudentIDCounter.objects.update_or_create(year=year, defaults={"last_number": max(numbers, default=0)})

    AdmissionApplication.objects.filter(status="accepted").update(status="approved")
    configuration, _ = AdmissionConfiguration.objects.get_or_create(
        defaults={
            "is_open": False,
            "instructions_en": "Complete every required field and upload clear supporting documents.",
            "instructions_am": "ሁሉንም አስፈላጊ መረጃዎች ይሙሉ እና ግልጽ የድጋፍ ሰነዶችን ይስቀሉ።",
            "required_fields": ["contact_number", "residential_address", "guardian_address", "previous_school", "previous_grade"],
        },
    )
    requirements = [
        ("student_photo", "Recent student photograph", "የቅርብ ጊዜ የተማሪ ፎቶ", ["jpg", "jpeg", "png"], 1),
        ("previous_academic", "Previous academic document", "የቀድሞ ትምህርት ሰነድ", ["pdf", "jpg", "jpeg", "png", "docx"], 2),
        ("identity_document", "Required identity document", "አስፈላጊ የመታወቂያ ሰነድ", ["pdf", "jpg", "jpeg", "png"], 3),
    ]
    for code, title_en, title_am, extensions, order in requirements:
        AdmissionDocumentRequirement.objects.get_or_create(
            configuration=configuration, code=code,
            defaults={
                "title_en": title_en, "title_am": title_am, "required": True,
                "allowed_extensions": extensions, "order": order,
            },
        )
    academic_year = AcademicYear.objects.filter(is_current=True).first()
    if academic_year:
        for grade in GradeLevel.objects.filter(code__in=["G9", "G10", "G11", "G12"]):
            try:
                number = int("".join(character for character in grade.code if character.isdigit()))
            except ValueError:
                continue
            streams = ["general"] if number in {9, 10} else ["natural_science", "social_science"]
            AdmissionGradeOption.objects.get_or_create(
                configuration=configuration, academic_year=academic_year, grade=grade,
                defaults={"available_streams": streams, "is_enabled": True},
            )


def reverse_backfill(apps, schema_editor):
    # Student identity history is authoritative and must not be deleted by a rollback.
    pass


class Migration(migrations.Migration):
    dependencies = [("students", "0003_admissionapplication_applicant_token_hash_and_more")]
    operations = [migrations.RunPython(backfill, reverse_backfill)]
