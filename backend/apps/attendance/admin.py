from django.contrib import admin
from .models import AttendanceCredential, AttendanceRecord, AttendanceScan, AttendanceSession, StaffAttendance
admin.site.register([AttendanceCredential, AttendanceRecord, AttendanceScan, AttendanceSession, StaffAttendance])
