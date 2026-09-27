from django.contrib import admin
from .models import (AcademicYear, Assignment, AssignmentSubmission, Certificate, ClassRoom, Department, Exam,
                     ExamResult, GradeLevel, GradingBand, GradingScale, ReportCard, Section, StaffProfile, Subject,
                     SubjectOffering, TeacherAssignment, TimetableSlot)

@admin.register(AcademicYear)
class AcademicYearAdmin(admin.ModelAdmin):
    list_display = ("name", "start_date", "end_date", "status", "is_current")

@admin.register(ClassRoom)
class ClassRoomAdmin(admin.ModelAdmin):
    list_display = ("name", "academic_year", "grade", "section", "capacity", "shift")
    list_filter = ("academic_year", "grade", "shift")

@admin.register(ExamResult)
class ExamResultAdmin(admin.ModelAdmin):
    list_display = ("exam", "enrollment", "mark", "percentage", "letter_grade", "approved_at")

admin.site.register([Assignment, AssignmentSubmission, Certificate, Department, Exam, GradeLevel, GradingBand,
                     GradingScale, ReportCard, Section, StaffProfile, Subject, SubjectOffering, TeacherAssignment,
                     TimetableSlot])
