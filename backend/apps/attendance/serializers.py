from rest_framework import serializers
from .models import AttendanceRecord, AttendanceSession, StaffAttendance

class AttendanceRecordSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source="enrollment.student.full_name", read_only=True)
    student_id = serializers.CharField(source="enrollment.student.student_id", read_only=True)
    class Meta:
        model = AttendanceRecord
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at", "recorded_at", "recorded_by", "source")

class AttendanceSessionSerializer(serializers.ModelSerializer):
    records = AttendanceRecordSerializer(many=True, read_only=True)
    summary = serializers.SerializerMethodField()
    class Meta:
        model = AttendanceSession
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at", "taken_by")
    def get_summary(self, obj) -> dict[str, int]:
        return {key: obj.records.filter(status=key).count() for key, _ in AttendanceRecord.Status.choices}

class AttendanceBulkSerializer(serializers.Serializer):
    session = serializers.PrimaryKeyRelatedField(queryset=AttendanceSession.objects.all())
    records = serializers.ListField(child=serializers.DictField(), min_length=1, max_length=200)

class AttendanceScanSerializer(serializers.Serializer):
    token = serializers.CharField(min_length=12, write_only=True)
    session_id = serializers.UUIDField()
    idempotency_key = serializers.CharField(max_length=100)
    device_id = serializers.CharField(max_length=100, required=False, allow_blank=True)

class StaffAttendanceSerializer(serializers.ModelSerializer):
    class Meta:
        model = StaffAttendance
        fields = "__all__"
        read_only_fields = ("recorded_by",)
