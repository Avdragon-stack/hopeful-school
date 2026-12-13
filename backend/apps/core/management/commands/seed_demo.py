import os
import random
from datetime import date, time, timedelta
from decimal import Decimal
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from apps.accounts.models import AccessPermission, Role, RolePermission, User, UserRole
from apps.academics.models import (AcademicYear, ClassRoom, Department, Exam, ExamResult, GradeLevel, GradingBand,
                                   GradingScale, Section, StaffProfile, Subject, SubjectOffering, TeacherAssignment)
from apps.attendance.models import AttendanceRecord, AttendanceSession
from apps.communications.models import Announcement, SchoolEvent
from apps.core.models import AuditLog, SchoolSetting, SystemConfiguration, SystemModule
from apps.core.module_control import MODULE_DEFINITIONS
from apps.finance.models import FeeType, Invoice, InvoiceItem, Payment
from apps.identity.models import ConsentDocument
from apps.students.models import (
    AdmissionApplication, AdmissionConfiguration, AdmissionDocumentRequirement, AdmissionGradeOption,
    Enrollment, Guardian, Student, StudentGuardian, StudentIDCounter, StudentIDHistory,
)

ROLES = [
    ("super-administrator", "Super Administrator"), ("admin", "Administrator"), ("security-staff", "Security Staff"),
    ("school-owner", "School Owner"), ("principal", "Principal"),
    ("vice-principal", "Vice Principal"), ("registrar", "Registrar"), ("academic-director", "Academic Director"),
    ("department-head", "Department Head"), ("teacher", "Teacher"), ("class-advisor", "Class Advisor"),
    ("accountant", "Accountant"), ("cashier", "Cashier"), ("librarian", "Librarian"),
    ("counselor", "Counselor"), ("receptionist", "Receptionist"), ("parent-guardian", "Parent/Guardian"),
    ("student", "Student"),
]
MODULES = ["students", "admissions", "identity", "documents", "academics", "staff", "timetable", "exams", "grades", "assignments", "fees", "payments", "announcements", "events", "library", "transport", "inventory"]
SPECIAL = [
    "dashboard.view", "accounts.approve", "roles.assign", "attendance.manage", "grades.enter",
    "grades.approve", "payments.refund", "reports.view", "users.manage", "settings.manage",
    "search.use", "audit.view", "notifications.view", "discipline.manage", "counseling.manage",
    "payroll.manage", "payments.initiate", "assignments.submit", "photos.capture_self", "photos.review", "photos.view_assigned", "photos.view_linked",
    "consents.record_linked", "consents.override", "idcards.issue", "idcards.revoke", "idcards.view_self", "idcards.verify_gate",
    "modules.manage", "security.view", "admissions.enroll",
]
ROLE_MODULES = {
    "admin": MODULES + ["reports", "settings", "audit", "accounts", "roles"],
    "security-staff": [],
    "school-owner": MODULES + ["reports", "settings", "audit"],
    "principal": ["students", "admissions", "identity", "documents", "academics", "staff", "timetable", "exams", "grades", "assignments", "announcements", "events", "transport", "discipline"],
    "vice-principal": ["students", "admissions", "academics", "staff", "timetable", "exams", "grades", "announcements", "events", "discipline"],
    "registrar": ["students", "admissions", "identity", "documents", "academics"],
    "academic-director": ["students", "academics", "staff", "timetable", "exams", "grades", "assignments", "announcements"],
    "department-head": ["students", "academics", "timetable", "exams", "grades", "assignments"],
    "teacher": ["students", "timetable", "exams", "grades", "assignments", "announcements", "events"],
    "class-advisor": ["students", "timetable", "exams", "grades", "assignments", "announcements", "events"],
    "accountant": ["fees", "payments"], "cashier": ["payments"], "librarian": ["library"],
    "counselor": ["students"], "receptionist": ["students", "admissions", "announcements", "events"],
    "parent-guardian": ["students", "timetable", "exams", "grades", "assignments", "payments", "announcements", "events"],
    "student": ["students", "timetable", "exams", "grades", "assignments", "payments", "announcements", "events"],
}

class Command(BaseCommand):
    help = "Create explicitly labelled development/demo records and all requested RBAC roles."

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Demo data seeding is disabled outside DEBUG mode.")
        password = os.getenv("DEMO_PASSWORD", "")
        if len(password) < 14:
            raise CommandError("Set DEMO_PASSWORD to a unique value of at least 14 characters.")
        school = SchoolSetting.objects.first()
        if not school:
            school = SchoolSetting.objects.create(name="Hopeful Generation Academy")
        school.name = "Hopeful Generation Academy"
        school.motto = "Growing knowledge, character and hope"
        school.email = "hello@hopefulgeneration.edu.et"
        school.phone = "+251 11 555 0198"
        school.address = "Addis Ababa, Ethiopia"
        school.primary_color = "#173F73"
        school.accent_color = "#D6A63B"
        school.save()
        SystemConfiguration.objects.get_or_create()
        for definition in MODULE_DEFINITIONS:
            SystemModule.objects.update_or_create(
                code=definition.code,
                defaults={"name_en": definition.name_en, "name_am": definition.name_am},
            )
        consent_texts = {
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
        for language, body in consent_texts.items():
            ConsentDocument.objects.update_or_create(
                version="hga-photo-v1", language=language, purpose=ConsentDocument.Purpose.PROTECTED_PHOTO,
                defaults={"title": "Protected photo and digital ID consent", "body": body, "is_active": True},
            )
        permissions = {}
        for module in MODULES:
            for action in ("view", "create", "update", "delete"):
                code = f"{module}.{action}"
                permissions[code], _ = AccessPermission.objects.get_or_create(code=code, defaults={"name": code.replace(".", " ").title(), "module": module})
        for code in SPECIAL:
            permissions[code], _ = AccessPermission.objects.get_or_create(code=code, defaults={"name": code.replace(".", " ").title(), "module": code.split(".")[0]})
        roles = {}
        self_requestable = {"teacher", "student", "parent-guardian", "security-staff"}
        protected_roles = {"super-administrator", "admin", "school-owner"}
        authority_levels = {
            "super-administrator": 1, "school-owner": 1, "admin": 2,
            "principal": 3, "vice-principal": 3, "registrar": 3,
            "academic-director": 3, "department-head": 3, "accountant": 3,
            "cashier": 3, "librarian": 3, "counselor": 3, "receptionist": 3,
            "security-staff": 3,
        }
        for code, name in ROLES:
            roles[code], _ = Role.objects.update_or_create(
                code=code,
                defaults={
                    "name": name, "description": f"System role: {name}",
                    "is_self_requestable": code in self_requestable,
                    "is_protected": code in protected_roles,
                    "authority_level": authority_levels.get(code, 4),
                },
            )
        all_permissions = list(AccessPermission.objects.all())
        for permission in all_permissions:
            RolePermission.objects.get_or_create(role=roles["super-administrator"], permission=permission)
        limited_actions = {
            "parent-guardian": {module: {"view"} for module in ROLE_MODULES["parent-guardian"]},
            "student": {module: {"view"} for module in ROLE_MODULES["student"]},
            "teacher": {"students": {"view"}, "timetable": {"view"}, "exams": {"view", "create", "update"}, "grades": {"view", "create", "update"}, "assignments": {"view", "create", "update"}, "announcements": {"view"}, "events": {"view"}},
            "class-advisor": {"students": {"view", "update"}, "timetable": {"view"}, "exams": {"view", "create", "update"}, "grades": {"view", "create", "update"}, "assignments": {"view", "create", "update"}, "announcements": {"view"}, "events": {"view"}},
            "cashier": {"payments": {"view", "create"}},
            "counselor": {"students": {"view"}},
            "librarian": {"library": {"view", "create", "update"}},
            "receptionist": {"students": {"view", "create", "update"}, "admissions": {"view", "create", "update"}, "announcements": {"view"}, "events": {"view"}},
            "security-staff": {},
        }
        for role_code, modules in ROLE_MODULES.items():
            role = roles[role_code]
            RolePermission.objects.filter(role=role).delete()
            policy = limited_actions.get(role_code)
            allowed = [p for p in all_permissions if p.module in modules and (policy is None or p.code.rsplit(".", 1)[-1] in policy.get(p.module, set()))]
            for p in allowed: RolePermission.objects.get_or_create(role=role, permission=p)
            for special in ("dashboard.view", "search.use", "notifications.view"):
                RolePermission.objects.get_or_create(role=role, permission=permissions[special])
        for role_code in ("teacher", "class-advisor"):
            RolePermission.objects.get_or_create(role=roles[role_code], permission=permissions["academics.view"])
        special_roles = {
            "accounts.approve": ["admin", "school-owner"],
            "roles.assign": ["admin", "school-owner"],
            "attendance.manage": ["principal", "vice-principal", "academic-director", "teacher", "class-advisor"],
            "grades.enter": ["teacher", "class-advisor", "department-head", "academic-director"],
            "grades.approve": ["department-head", "academic-director", "principal"],
            "reports.view": ["school-owner", "principal", "vice-principal", "registrar", "academic-director", "accountant"],
            "audit.view": ["school-owner", "principal"], "settings.manage": ["admin", "school-owner"],
            "users.manage": ["admin", "school-owner", "principal"], "payments.refund": ["accountant"],
            "discipline.manage": ["principal", "vice-principal", "counselor"], "counseling.manage": ["counselor", "principal"],
            "payroll.manage": ["school-owner", "accountant"],
            "payments.initiate": ["admin", "accountant", "cashier", "parent-guardian", "student"],
            "assignments.submit": ["student"],
            "photos.capture_self": ["admin", "teacher", "student", "parent-guardian", "security-staff"],
            "photos.review": ["admin", "school-owner", "principal"],
            "photos.view_assigned": ["teacher", "class-advisor"],
            "photos.view_linked": ["parent-guardian"],
            "consents.record_linked": ["parent-guardian"],
            "consents.override": ["admin", "school-owner", "principal"],
            "idcards.issue": ["admin", "school-owner", "principal"],
            "idcards.revoke": ["admin", "school-owner", "principal"],
            "idcards.view_self": ["admin", "teacher", "student", "parent-guardian", "security-staff"],
            "idcards.verify_gate": ["admin", "security-staff"],
            "modules.manage": ["admin", "school-owner"],
            "security.view": ["admin", "school-owner", "principal"],
            "admissions.enroll": ["admin", "school-owner", "principal", "registrar"],
        }
        for pcode, role_codes in special_roles.items():
            for role_code in role_codes: RolePermission.objects.get_or_create(role=roles[role_code], permission=permissions[pcode])

        demo_users = {}
        for index, (role_code, role_name) in enumerate(ROLES):
            email = "admin@demo.edumanage.et" if role_code == "super-administrator" else ("hga-admin@demo.edumanage.et" if role_code == "admin" else f"{role_code}@demo.edumanage.et")
            first = role_name.split()[0]
            user, created = User.objects.get_or_create(email=email, defaults={"username": role_code, "first_name": first, "last_name": "Demo", "is_demo_account": True, "is_staff": role_code == "super-administrator", "is_superuser": role_code == "super-administrator"})
            if created or not user.has_usable_password(): user.set_password(password)
            user.account_status = User.AccountStatus.ACTIVE
            user.email_verified_at = user.email_verified_at or timezone.now()
            user.save()
            UserRole.objects.get_or_create(user=user, role=roles[role_code])
            demo_users[role_code] = user

        academic_year, _ = AcademicYear.objects.get_or_create(name="2026/27", defaults={"start_date": date(2026, 9, 7), "end_date": date(2027, 7, 8), "status": "open", "is_current": True})
        department, _ = Department.objects.get_or_create(code="SCI", defaults={"name": "Science & Technology"})
        teacher, _ = StaffProfile.objects.get_or_create(user=demo_users["teacher"], defaults={"employee_id": "TCH-0024", "department": department, "employment_date": date(2021, 9, 1), "qualification": "MSc Mathematics", "specialization": "Mathematics", "is_teacher": True})
        advisor, _ = StaffProfile.objects.get_or_create(user=demo_users["class-advisor"], defaults={"employee_id": "TCH-0018", "department": department, "employment_date": date(2020, 9, 1), "qualification": "BSc Physics", "specialization": "Physics", "is_teacher": True})
        for role_code in ("principal", "vice-principal", "academic-director", "department-head", "accountant", "cashier", "librarian", "counselor", "receptionist", "registrar"):
            StaffProfile.objects.get_or_create(user=demo_users[role_code], defaults={"employee_id": f"EMP-{list(demo_users).index(role_code)+1:04d}", "department": department, "employment_date": date(2022, 9, 1), "is_teacher": role_code in {"academic-director", "department-head"}})
        sections = {name: Section.objects.get_or_create(name=name)[0] for name in "ABC"}
        classes = []
        for grade_num in range(9, 13):
            grade, _ = GradeLevel.objects.get_or_create(code=f"G{grade_num}", defaults={"name": f"Grade {grade_num}", "order": grade_num})
            for sec in sections.values():
                room, _ = ClassRoom.objects.get_or_create(academic_year=academic_year, grade=grade, section=sec, defaults={"name": f"Grade {grade_num}{sec.name}", "room": f"{grade_num}{ord(sec.name)-64:02d}", "capacity": 36, "advisor": advisor if sec.name == "A" else None})
                classes.append(room)
        admission_configuration, _ = AdmissionConfiguration.objects.get_or_create(
            defaults={
                "is_open": False,
                "instructions_en": "Complete every required field and upload clear supporting documents.",
                "instructions_am": "ሁሉንም አስፈላጊ መረጃዎች ይሙሉ እና ግልጽ የድጋፍ ሰነዶችን ይስቀሉ።",
                "required_fields": ["contact_number", "residential_address", "guardian_address", "previous_school", "previous_grade"],
            },
        )
        for grade_num in range(9, 13):
            AdmissionGradeOption.objects.update_or_create(
                configuration=admission_configuration,
                academic_year=academic_year,
                grade=GradeLevel.objects.get(code=f"G{grade_num}"),
                defaults={
                    "available_streams": ["general"] if grade_num < 11 else ["natural_science", "social_science"],
                    "is_enabled": True,
                },
            )
        for code, title_en, title_am, extensions, order in (
            ("student_photo", "Recent student photograph", "የቅርብ ጊዜ የተማሪ ፎቶ", ["jpg", "jpeg", "png"], 1),
            ("previous_academic", "Previous academic document", "የቀድሞ ትምህርት ሰነድ", ["pdf", "jpg", "jpeg", "png", "docx"], 2),
            ("identity_document", "Required identity document", "አስፈላጊ የመታወቂያ ሰነድ", ["pdf", "jpg", "jpeg", "png"], 3),
        ):
            AdmissionDocumentRequirement.objects.update_or_create(
                configuration=admission_configuration,
                code=code,
                defaults={
                    "title_en": title_en, "title_am": title_am, "required": True,
                    "allowed_extensions": extensions, "order": order,
                },
            )
        subject_names = [("MATH", "Mathematics"), ("PHYS", "Physics"), ("CHEM", "Chemistry"), ("BIOL", "Biology"), ("ENG", "English"), ("AMH", "Amharic"), ("ICT", "ICT"), ("CIV", "Civics"), ("HIST", "History"), ("GEO", "Geography")]
        subjects = {}
        for code, name in subject_names: subjects[code], _ = Subject.objects.get_or_create(code=code, defaults={"name": name, "department": department if code in {"MATH", "PHYS", "CHEM", "BIOL", "ICT"} else None})
        math_offering, _ = SubjectOffering.objects.get_or_create(academic_year=academic_year, subject=subjects["MATH"], grade=GradeLevel.objects.get(code="G9"), defaults={"periods_per_week": 5})
        TeacherAssignment.objects.get_or_create(teacher=teacher, offering=math_offering, classroom=classes[0])
        scale, _ = GradingScale.objects.get_or_create(name="Standard A–F", academic_year=academic_year, defaults={"is_default": True})
        for letter, low, high, passing in [("A", 90, 100, True), ("B", 80, 89.99, True), ("C", 70, 79.99, True), ("D", 60, 69.99, True), ("F", 0, 59.99, False)]:
            GradingBand.objects.get_or_create(scale=scale, letter=letter, defaults={"minimum": low, "maximum": high, "is_passing": passing})

        names = [("Hanna", "Mekdes", "Bekele", "female"), ("Dawit", "Tesfaye", "Kebede", "male"), ("Liya", "Aster", "Tadesse", "female"), ("Nahom", "Getachew", "Alemu", "male"), ("Eden", "Meron", "Girma", "female"), ("Bereket", "Abel", "Lemma", "male"), ("Sara", "Rahel", "Worku", "female"), ("Yonas", "Samuel", "Desta", "male")]
        rng = random.SystemRandom()
        created_students = []
        for i in range(48):
            first, middle, last, gender = names[i % len(names)]
            admission_number = f"ADM-26-{i+1:04d}"
            student = Student.objects.filter(admission_number=admission_number).first()
            if not student:
                student = Student.objects.create(
                    student_id=f"HGA-{i+1:04d}-26", admission_number=admission_number,
                    first_name=first, middle_name=middle, last_name=last, gender=gender,
                    date_of_birth=date(2009 + (i % 4), (i % 12)+1, (i % 27)+1),
                    admission_date=date(2026, 9, 7), enrollment_year=2026,
                    region="Addis Ababa", city="Addis Ababa", sub_city="Bole",
                    status="active", phone=f"+251911{100000+i}",
                )
            official = student.student_id.startswith("HGA-")
            StudentIDHistory.objects.get_or_create(
                student=student,
                defaults={
                    "generated_student_id": student.student_id,
                    "enrollment_year": 2026,
                    "sequence_number": i + 1 if official else None,
                    "generated_by": demo_users["super-administrator"],
                },
            )
            classroom = classes[i % len(classes)]
            Enrollment.objects.get_or_create(student=student, academic_year=academic_year, defaults={"classroom": classroom, "enrollment_date": date(2026, 9, 7), "roll_number": str(i+1)})
            created_students.append(student)
        highest_sequence = StudentIDHistory.objects.filter(
            enrollment_year=2026, sequence_number__isnull=False,
        ).order_by("-sequence_number").values_list("sequence_number", flat=True).first() or 0
        StudentIDCounter.objects.update_or_create(year=2026, defaults={"last_number": highest_sequence})
        parent = demo_users["parent-guardian"]
        guardian, _ = Guardian.objects.get_or_create(user=parent, defaults={"first_name": "Mulu", "last_name": "Bekele", "phone": "+251911200100", "email": parent.email, "occupation": "Engineer"})
        StudentGuardian.objects.get_or_create(student=created_students[0], guardian=guardian, defaults={"relationship": "mother", "is_primary": True, "is_emergency_contact": True})
        student_user = demo_users["student"]
        if not created_students[0].user_id:
            created_students[0].user = student_user
            created_students[0].account_status = Student.AccountStatus.ACTIVE
            created_students[0].save(update_fields=["user", "account_status", "updated_at"])

        today = timezone.localdate()
        for day_offset in range(7):
            day = today - timedelta(days=day_offset)
            session, _ = AttendanceSession.objects.get_or_create(classroom=classes[0], date=day, period_label="Daily", defaults={"taken_by": demo_users["teacher"], "opened_at": timezone.now()})
            for enrollment in Enrollment.objects.filter(classroom=classes[0]):
                roll = int(enrollment.roll_number or 0)
                status_value = "absent" if (roll + day_offset) % 17 == 0 else "late" if (roll + day_offset) % 11 == 0 else "present"
                AttendanceRecord.objects.get_or_create(session=session, enrollment=enrollment, defaults={"status": status_value, "recorded_by": demo_users["teacher"]})
        exam, _ = Exam.objects.get_or_create(academic_year=academic_year, classroom=classes[0], subject=subjects["MATH"], title="Term 1 Mathematics", defaults={"exam_type": "midterm", "exam_date": today + timedelta(days=12), "starts_at": time(9, 0), "duration_minutes": 90, "room": classes[0].room, "maximum_mark": 100, "weight_percent": 30, "invigilator": teacher})
        for enrollment in Enrollment.objects.filter(classroom=classes[0]):
            mark = Decimal(rng.randint(62, 98))
            ExamResult.objects.get_or_create(exam=exam, enrollment=enrollment, defaults={"mark": mark, "percentage": mark, "letter_grade": "A" if mark >= 90 else "B" if mark >= 80 else "C" if mark >= 70 else "D", "is_passing": True, "entered_by": demo_users["teacher"]})
        tuition, _ = FeeType.objects.get_or_create(code="TUITION", defaults={"name": "Monthly tuition", "is_recurring": True})
        for i, student in enumerate(created_students[:16]):
            total = Decimal("3500.00")
            paid = Decimal("3500.00") if i < 6 else Decimal("2000.00") if i < 10 else Decimal("0")
            invoice, _ = Invoice.objects.get_or_create(invoice_number=f"INV-2026-{i+1:05d}", defaults={"student": student, "academic_year": academic_year, "issue_date": today.replace(day=1), "due_date": today.replace(day=min(10, today.day)), "subtotal": total, "total": total, "paid_total": paid, "balance": total-paid, "status": "paid" if paid == total else "partial" if paid else "overdue"})
            InvoiceItem.objects.get_or_create(invoice=invoice, fee_type=tuition, defaults={"description": "September tuition", "quantity": 1, "unit_amount": total, "line_total": total})
            if paid:
                Payment.objects.get_or_create(payment_number=f"PAY-DEMO-{i+1:05d}", defaults={"invoice": invoice, "amount": paid, "method": "cash", "status": "successful", "idempotency_key": f"seed-payment-{i+1}", "initiated_by": demo_users["cashier"], "confirmed_by": demo_users["cashier"], "confirmed_at": timezone.now()-timedelta(days=i % 12), "provider": "development-seed"})
        AdmissionApplication.objects.get_or_create(application_number="APP-2026-0042", defaults={"academic_year": academic_year, "applying_grade": GradeLevel.objects.get(code="G9"), "first_name": "Ruth", "middle_name": "Solomon", "last_name": "Birhanu", "gender": "female", "date_of_birth": date(2012, 3, 4), "guardian_name": "Solomon Birhanu", "guardian_phone": "+251911300300", "status": "review", "submitted_at": timezone.now()})
        Announcement.objects.get_or_create(title="Welcome to the 2026/27 academic year", defaults={"body": "We are delighted to welcome our students and families to a new year of learning.", "audience": "all", "author": demo_users["principal"], "published_at": timezone.now()-timedelta(hours=3), "is_pinned": True})
        Announcement.objects.get_or_create(title="Parent–teacher conference", defaults={"body": "Conference appointments are now open.", "audience": "parents", "author": demo_users["principal"], "published_at": timezone.now()-timedelta(days=1)})
        SchoolEvent.objects.get_or_create(title="Parent–teacher conference", defaults={"description": "Term progress conversations", "event_type": "parent_meeting", "starts_at": timezone.now()+timedelta(days=5), "ends_at": timezone.now()+timedelta(days=5, hours=4), "location": "Main Hall", "audience": "parents", "created_by": demo_users["principal"]})
        SchoolEvent.objects.get_or_create(title="Science & innovation fair", defaults={"description": "Student projects and demonstrations", "event_type": "activity", "starts_at": timezone.now()+timedelta(days=11), "ends_at": timezone.now()+timedelta(days=11, hours=6), "location": "Innovation Lab", "audience": "all", "created_by": demo_users["academic-director"]})
        AuditLog.objects.get_or_create(action="demo.seed", resource_type="system", resource_id="demo", defaults={"actor": demo_users["super-administrator"], "after": {"label": "DEVELOPMENT DEMO DATA"}})
        self.stdout.write(self.style.SUCCESS(f"Demo data ready. Login: admin@demo.edumanage.et / {password}"))
