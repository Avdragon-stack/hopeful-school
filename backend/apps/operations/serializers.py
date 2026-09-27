from rest_framework import serializers
from .models import (BookLoan, CounselingSession, DisciplineRecord, InventoryItem, LibraryBook,
                     StaffLeave, TransportRoute, Vehicle)

class LibraryBookSerializer(serializers.ModelSerializer):
    available_copies = serializers.IntegerField(read_only=True)
    class Meta:
        model = LibraryBook
        exclude = ("deleted_at",)

class BookLoanSerializer(serializers.ModelSerializer):
    book_title = serializers.CharField(source="copy.book.title", read_only=True)
    borrower_name = serializers.SerializerMethodField()

    class Meta:
        model = BookLoan
        fields = "__all__"
        read_only_fields = ("borrowed_at", "returned_at", "fine_amount", "issued_by", "book_title", "borrower_name")

    def get_borrower_name(self, obj) -> str:
        if obj.student_id:
            return obj.student.full_name
        if obj.staff_id:
            return obj.staff.user.get_full_name()
        return ""

    def validate(self, attrs):
        student, staff = attrs.get("student"), attrs.get("staff")
        if bool(student) == bool(staff):
            raise serializers.ValidationError("Select exactly one student or staff borrower.")
        return attrs

class VehicleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Vehicle
        exclude = ("deleted_at",)
        extra_kwargs = {"driver_license": {"write_only": True}}

class TransportRouteSerializer(serializers.ModelSerializer):
    class Meta:
        model = TransportRoute
        exclude = ("deleted_at",)

class InventoryItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = InventoryItem
        exclude = ("deleted_at",)

class DisciplineRecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = DisciplineRecord
        fields = "__all__"
        read_only_fields = ("created_by",)

class CounselingSessionSerializer(serializers.ModelSerializer):
    class Meta:
        model = CounselingSession
        fields = "__all__"
        read_only_fields = ("created_by",)

class StaffLeaveSerializer(serializers.ModelSerializer):
    class Meta:
        model = StaffLeave
        fields = "__all__"
        read_only_fields = ("approved_by",)
