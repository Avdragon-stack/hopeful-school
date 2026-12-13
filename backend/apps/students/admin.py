from django.contrib import admin
from .models import AdmissionApplication, Enrollment, Guardian, IdentityVerification, Student, StudentDocument, StudentGuardian

@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ("student_id", "full_name", "gender", "status", "admission_date")
    search_fields = ("student_id", "admission_number", "first_name", "middle_name", "last_name")
    list_filter = ("status", "gender")
    exclude = ("fayda_encrypted", "passport_number_encrypted")

admin.site.register([AdmissionApplication, Enrollment, Guardian, IdentityVerification, StudentDocument, StudentGuardian])
