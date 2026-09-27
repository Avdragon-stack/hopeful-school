from rest_framework import serializers

from .models import ConsentDocument, DigitalID, GuardianConsent, ProtectedPhoto


class ConsentDocumentSerializer(serializers.ModelSerializer):
    class Meta:
        model = ConsentDocument
        fields = ("id", "version", "language", "purpose", "title", "body", "text_hash", "effective_from")
        read_only_fields = fields


class GuardianConsentCreateSerializer(serializers.Serializer):
    subject_id = serializers.IntegerField()
    document_id = serializers.UUIDField()
    decision = serializers.ChoiceField(choices=GuardianConsent.Decision.choices)
    attestation = serializers.BooleanField()
    reason = serializers.CharField(max_length=500, required=False, allow_blank=True)

    def validate_attestation(self, value):
        if value is not True:
            raise serializers.ValidationError("The guardian attestation must be accepted.")
        return value


class GuardianConsentSerializer(serializers.ModelSerializer):
    guardian_name = serializers.CharField(source="guardian.get_full_name", read_only=True)
    subject_name = serializers.CharField(source="subject.get_full_name", read_only=True)
    document_version = serializers.CharField(source="document.version", read_only=True)

    class Meta:
        model = GuardianConsent
        fields = (
            "id", "subject", "subject_name", "guardian", "guardian_name", "document", "document_version",
            "decision", "document_text_hash", "signed_at", "reason",
        )
        read_only_fields = fields


class CaptureSubmitSerializer(serializers.Serializer):
    token = serializers.CharField(min_length=30, max_length=200)
    image = serializers.CharField(max_length=8_000_000, trim_whitespace=False)
    challenge_evidence = serializers.JSONField()


class LivenessSummarySerializer(serializers.Serializer):
    provider = serializers.CharField()
    result = serializers.CharField()
    score = serializers.DecimalField(max_digits=6, decimal_places=5, allow_null=True)
    production_grade = serializers.BooleanField()
    checked_at = serializers.DateTimeField()
    failure_code = serializers.CharField()


class ProtectedPhotoSerializer(serializers.ModelSerializer):
    user_name = serializers.CharField(source="user.get_full_name", read_only=True)
    user_email = serializers.EmailField(source="user.email", read_only=True)
    liveness = serializers.SerializerMethodField()
    photo_url = serializers.SerializerMethodField()

    class Meta:
        model = ProtectedPhoto
        fields = (
            "id", "user", "user_name", "user_email", "mime_type", "byte_size", "width", "height",
            "captured_at", "status", "quality_results", "approved_at", "expires_at", "liveness", "photo_url",
        )
        read_only_fields = fields

    def get_liveness(self, obj) -> dict:
        check = obj.capture_session.liveness_check
        return LivenessSummarySerializer(check).data

    def get_photo_url(self, obj) -> str:
        return f"/api/backend/identity/photos/{obj.id}/content/"


class PhotoReviewActionSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=["approved", "rejected", "retake"])
    reason = serializers.CharField(max_length=1000, required=False, allow_blank=True)

    def validate(self, attrs):
        if attrs["decision"] != "approved" and not attrs.get("reason", "").strip():
            raise serializers.ValidationError({"reason": "A reason is required for rejection or retake."})
        return attrs


class DigitalIDSerializer(serializers.ModelSerializer):
    user_name = serializers.CharField(source="user.get_full_name", read_only=True)
    roles = serializers.SerializerMethodField()
    photo_url = serializers.SerializerMethodField()
    qr_image_url = serializers.SerializerMethodField()

    class Meta:
        model = DigitalID
        fields = (
            "id", "card_number", "user_name", "roles", "photo_url", "qr_image_url",
            "issued_at", "valid_from", "valid_until", "status",
        )
        read_only_fields = fields

    def get_roles(self, obj) -> list[str]:
        return list(obj.user.role_links.filter(is_active=True).values_list("role__name", flat=True))

    def get_photo_url(self, obj) -> str:
        return f"/api/backend/identity/photos/{obj.photo_id}/content/"

    def get_qr_image_url(self, obj) -> str:
        return f"/api/backend/identity/cards/{obj.id}/qr/"


class GateVerifySerializer(serializers.Serializer):
    token = serializers.CharField(min_length=20, max_length=200)
    gate = serializers.CharField(max_length=100, required=False, allow_blank=True)
