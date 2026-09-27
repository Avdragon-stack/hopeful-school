import hashlib
import io
import random
import secrets
from datetime import timedelta

import qrcode
from django.conf import settings
from django.core import signing
from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema

from apps.accounts.models import User
from apps.accounts.permissions import HasAccessPermission, user_permission_codes, user_role_codes
from apps.core.encryption import decrypt_bytes, encrypt_bytes, encrypt_value
from apps.core.services import client_ip, record_audit
from apps.communications.models import Notification
from .models import (
    CaptureSession, ConsentDocument, DigitalID, GuardianConsent, IDScanEvent,
    LivenessCheck, PhotoAccessEvent, PhotoReview, ProtectedPhoto,
)
from .serializers import (
    CaptureSubmitSerializer, ConsentDocumentSerializer, DigitalIDSerializer, GateVerifySerializer,
    GuardianConsentCreateSerializer, GuardianConsentSerializer, PhotoReviewActionSerializer,
    ProtectedPhotoSerializer,
)
from .services import (
    decode_capture, digital_id_token, has_valid_guardian_consent, is_linked_guardian,
    issue_digital_id, latest_consent, liveness_provider_status, perform_liveness, user_is_minor,
)


def _eligible_for_capture(user):
    # Every human role that can enter the platform must complete the same photo
    # gate. Accounts without an assigned role cannot start capture.
    return user.is_superuser or bool(user_role_codes(user))


class CanReviewPhotos(permissions.BasePermission):
    """Allow the bootstrap identity-review surface without unlocking school data."""

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated or not user.is_active or user.account_status != User.AccountStatus.ACTIVE:
            return False
        codes = user_permission_codes(user)
        return user.is_superuser or "*" in codes or "photos.review" in codes


def _notify(user, title, message, action_url="/onboarding"):
    Notification.objects.create(
        recipient=user, notification_type="identity_security", title=title,
        message=message, action_url=action_url,
    )


class IdentityStatusView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request):
        photo = request.user.protected_photos.select_related("capture_session__liveness_check").first()
        active_card = request.user.digital_ids.filter(status=DigitalID.Status.ACTIVE).first()
        consent = latest_consent(request.user) if user_is_minor(request.user) else None
        return Response({
            "account_status": request.user.account_status,
            "is_minor": user_is_minor(request.user),
            "guardian_consent_required": user_is_minor(request.user),
            "guardian_consent_valid": has_valid_guardian_consent(request.user),
            "consent": GuardianConsentSerializer(consent).data if consent else None,
            "liveness_provider": liveness_provider_status(),
            "photo": ProtectedPhotoSerializer(photo).data if photo else None,
            "digital_id": DigitalIDSerializer(active_card).data if active_card else None,
        })


class ConsentDocumentListView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(responses=ConsentDocumentSerializer(many=True))
    def get(self, request):
        now = timezone.now()
        documents = ConsentDocument.objects.filter(
            is_active=True, effective_from__lte=now,
        ).filter(models.Q(effective_until__isnull=True) | models.Q(effective_until__gt=now)).order_by("language", "-effective_from")
        return Response(ConsentDocumentSerializer(documents, many=True).data)


class GuardianConsentOptionsView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request):
        guardian = getattr(request.user, "guardian_profile", None)
        if not guardian:
            return Response({"children": [], "documents": []})
        children = []
        for link in guardian.student_links.select_related("student__user").all():
            subject = link.student.user
            if not subject or not user_is_minor(subject):
                continue
            consent = latest_consent(subject)
            children.append({
                "subject_id": subject.pk, "name": link.student.full_name,
                "date_of_birth": link.student.date_of_birth,
                "relationship": link.relationship,
                "consent": GuardianConsentSerializer(consent).data if consent else None,
            })
        now = timezone.now()
        documents = ConsentDocument.objects.filter(is_active=True, effective_from__lte=now).filter(
            models.Q(effective_until__isnull=True) | models.Q(effective_until__gt=now)
        ).order_by("language", "-effective_from")
        return Response({"children": children, "documents": ConsentDocumentSerializer(documents, many=True).data})


class GuardianConsentView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(request=GuardianConsentCreateSerializer, responses={201: GuardianConsentSerializer})
    @transaction.atomic
    def post(self, request):
        payload = GuardianConsentCreateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        subject = User.objects.select_for_update().filter(pk=data["subject_id"]).first()
        if not subject or not user_is_minor(subject):
            raise ValidationError({"subject_id": "A valid minor account is required."})
        document = ConsentDocument.objects.filter(
            pk=data["document_id"], purpose=ConsentDocument.Purpose.PROTECTED_PHOTO,
            is_active=True, effective_from__lte=timezone.now(),
        ).filter(models.Q(effective_until__isnull=True) | models.Q(effective_until__gt=timezone.now())).first()
        if not document:
            raise ValidationError({"document_id": "This consent document is not active."})
        codes = user_permission_codes(request.user)
        can_override = request.user.is_superuser or "*" in codes or "consents.override" in codes
        if not can_override:
            if "consents.record_linked" not in codes or not is_linked_guardian(request.user, subject):
                raise PermissionDenied("Only a verified linked guardian may record this consent.")
        event = GuardianConsent.objects.create(
            subject=subject, guardian=request.user, document=document, decision=data["decision"],
            document_text_hash=document.text_hash, signed_at=timezone.now(),
            ip_address=client_ip(request), user_agent=request.META.get("HTTP_USER_AGENT", "")[:500],
            recorded_by=request.user, reason=data.get("reason", ""),
        )
        record_audit(request, f"identity.consent.{event.decision}", event)
        _notify(subject, "Guardian consent updated", f"Photo-capture consent was {event.decision}.")
        return Response(GuardianConsentSerializer(event).data, status=status.HTTP_201_CREATED)


class CaptureSessionView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "capture"

    @extend_schema(request=None, responses={201: OpenApiTypes.OBJECT})
    @transaction.atomic
    def post(self, request):
        user = User.objects.select_for_update().get(pk=request.user.pk)
        if user.account_status not in {User.AccountStatus.APPROVED, User.AccountStatus.ACTIVE} or not _eligible_for_capture(user):
            raise PermissionDenied("Role approval is required before live-photo capture.")
        if not has_valid_guardian_consent(user):
            raise PermissionDenied("Verified guardian consent is required before capturing a minor.")
        provider = liveness_provider_status()
        if not provider["available"]:
            from .services import LivenessUnavailable
            raise LivenessUnavailable()
        CaptureSession.objects.filter(user=user, status=CaptureSession.Status.ISSUED).update(status=CaptureSession.Status.CANCELLED)
        prompts = random.SystemRandom().sample(["turn_left", "turn_right", "blink", "look_forward"], 3)
        raw = secrets.token_urlsafe(40)
        capture = CaptureSession.objects.create(
            user=user, token_hash=CaptureSession.digest(raw), challenge=prompts,
            expires_at=CaptureSession.expiry(), ip_address=client_ip(request),
            user_agent=request.META.get("HTTP_USER_AGENT", "")[:500],
        )
        record_audit(request, "identity.capture.start", capture)
        return Response({
            "token": raw, "challenge": prompts, "expires_at": capture.expires_at,
            "liveness_provider": provider,
            "notice": "Development verification is not production biometric liveness." if provider["development_mode"] else "Production liveness verification is required.",
        }, status=status.HTTP_201_CREATED)


class CaptureSubmitView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "capture"

    @extend_schema(request=CaptureSubmitSerializer, responses={201: ProtectedPhotoSerializer})
    @transaction.atomic
    def post(self, request):
        payload = CaptureSubmitSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        capture = CaptureSession.objects.select_for_update().filter(
            token_hash=CaptureSession.digest(data["token"]), user=request.user,
        ).first()
        if not capture or capture.status != CaptureSession.Status.ISSUED or capture.expires_at <= timezone.now():
            field_name = CaptureSession._meta.get_field("token_hash").name.removesuffix("_hash")
            raise ValidationError({field_name: "The capture session is invalid, expired, or already used."})
        if not has_valid_guardian_consent(request.user):
            raise PermissionDenied("Guardian consent is no longer valid.")
        raw, mime, width, height, quality = decode_capture(data["image"])
        result = perform_liveness(
            image_bytes=raw, challenge=capture.challenge,
            challenge_evidence=data["challenge_evidence"],
        )
        capture.status = CaptureSession.Status.SUBMITTED if result.result == LivenessCheck.Result.PASSED else CaptureSession.Status.FAILED
        capture.consumed_at = timezone.now()
        capture.save(update_fields=["status", "consumed_at", "updated_at"])
        LivenessCheck.objects.create(
            capture_session=capture, provider=result.provider, provider_reference=result.reference,
            result=result.result, score=result.score, production_grade=result.production_grade,
            challenge_evidence=data["challenge_evidence"],
            raw_response_encrypted=encrypt_value(str(result.evidence)), failure_code=result.failure_code,
        )
        previous = request.user.protected_photos.filter(status=ProtectedPhoto.Status.APPROVED).first()
        photo = ProtectedPhoto.objects.create(
            user=request.user, capture_session=capture, encrypted_blob=encrypt_bytes(raw), mime_type=mime,
            byte_size=len(raw), checksum_sha256=hashlib.sha256(raw).hexdigest(), width=width, height=height,
            quality_results=quality,
            status=ProtectedPhoto.Status.PENDING_REVIEW if result.result == LivenessCheck.Result.PASSED else ProtectedPhoto.Status.RETAKE_REQUIRED,
            replaces=previous, retention_until=timezone.now() + timedelta(days=395),
        )
        record_audit(request, "identity.capture.submit", photo)
        if result.result == LivenessCheck.Result.PASSED:
            _notify(request.user, "Photo submitted", "Your protected photo is awaiting administrator review.")
        return Response(ProtectedPhotoSerializer(photo).data, status=status.HTTP_201_CREATED)


class PhotoReviewViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ProtectedPhotoSerializer
    permission_classes = [CanReviewPhotos]
    permission_code = "photos.review"
    filterset_fields = ("status",)
    search_fields = ("user__email", "user__first_name", "user__last_name")

    def get_queryset(self):
        return ProtectedPhoto.objects.select_related("user", "capture_session__liveness_check").order_by("captured_at")

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def review(self, request, pk=None):
        photo = ProtectedPhoto.objects.select_for_update().select_related("user", "capture_session__liveness_check").get(pk=pk)
        payload = PhotoReviewActionSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        if photo.status != ProtectedPhoto.Status.PENDING_REVIEW:
            raise ValidationError("This photo is not awaiting review.")
        decision = payload.validated_data["decision"]
        reason = payload.validated_data.get("reason", "").strip()
        check = photo.capture_session.liveness_check
        if decision == PhotoReview.Decision.APPROVED:
            if check.result != LivenessCheck.Result.PASSED:
                raise ValidationError("A passed liveness result is required.")
            if settings.REQUIRE_PRODUCTION_LIVENESS and not check.production_grade:
                raise ValidationError("Production-grade liveness evidence is required before approval.")
            user = User.objects.select_for_update().get(pk=photo.user_id)
            if user.account_status not in {User.AccountStatus.APPROVED, User.AccountStatus.ACTIVE}:
                raise ValidationError("The account is not eligible for photo approval.")
            ProtectedPhoto.objects.filter(user=user, status=ProtectedPhoto.Status.APPROVED).exclude(pk=photo.pk).update(status=ProtectedPhoto.Status.REVOKED)
            photo.status = ProtectedPhoto.Status.APPROVED
            photo.approved_at = timezone.now()
            photo.expires_at = timezone.now() + timedelta(days=365)
            photo.save(update_fields=["status", "approved_at", "expires_at", "updated_at"])
            if user.account_status == User.AccountStatus.APPROVED:
                user.account_status = User.AccountStatus.ACTIVE
                user.save(update_fields=["account_status"])
            card = issue_digital_id(user, photo, request.user)
            _notify(user, "Identity approved", f"Your digital ID {card.card_number} is ready.", "/digital-id")
        else:
            photo.status = ProtectedPhoto.Status.REJECTED if decision == PhotoReview.Decision.REJECTED else ProtectedPhoto.Status.RETAKE_REQUIRED
            photo.save(update_fields=["status", "updated_at"])
            _notify(photo.user, "Photo review update", reason or "A new live capture is required.")
        review = PhotoReview.objects.create(
            photo=photo, reviewer=request.user, decision=decision, reason=reason,
        )
        record_audit(request, f"identity.photo.{decision}", review)
        return Response(ProtectedPhotoSerializer(photo).data)


class PhotoContentView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(responses={(200, "image/jpeg"): OpenApiTypes.BINARY})
    def get(self, request, pk):
        photo = ProtectedPhoto.objects.select_related("user").filter(pk=pk).first()
        if not photo:
            raise ValidationError("Photo not found.")
        codes = user_permission_codes(request.user)
        allowed = request.user == photo.user or request.user.is_superuser or "*" in codes or "photos.review" in codes
        purpose = "self" if request.user == photo.user else "administration"
        if not allowed and "photos.view_assigned" in codes:
            student = getattr(photo.user, "student_profile", None)
            allowed = bool(student and student.enrollments.filter(
                status="active", classroom__teacher_assignments__teacher__user=request.user,
            ).exists())
            purpose = "assigned_class"
        if not allowed and "idcards.verify_gate" in codes:
            grant = request.query_params.get("grant", "")
            try:
                data = signing.loads(grant, salt="hga-gate-photo", max_age=60)
                allowed = data == {"photo": str(photo.id), "actor": request.user.pk}
                purpose = "gate_verification"
            except signing.BadSignature:
                allowed = False
        if not allowed:
            raise PermissionDenied("You are not authorized to view this protected photo.")
        raw = decrypt_bytes(photo.encrypted_blob)
        if not raw:
            raise ValidationError("Protected photo could not be decrypted.")
        PhotoAccessEvent.objects.create(
            photo=photo, actor=request.user, purpose=purpose, ip_address=client_ip(request),
            user_agent=request.META.get("HTTP_USER_AGENT", "")[:500],
        )
        response = HttpResponse(raw, content_type=photo.mime_type)
        response["Cache-Control"] = "private, no-store, max-age=0"
        response["Content-Disposition"] = "inline"
        response["X-Content-Type-Options"] = "nosniff"
        return response


class MyDigitalIDView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(responses=DigitalIDSerializer)
    def get(self, request):
        card = request.user.digital_ids.select_related("photo", "user").filter(status=DigitalID.Status.ACTIVE).first()
        if not card:
            return Response({"message": "No active digital ID is available."}, status=status.HTTP_404_NOT_FOUND)
        if request.user.account_status != User.AccountStatus.ACTIVE or card.valid_until < timezone.localdate():
            return Response({"message": "The digital ID is not currently valid."}, status=status.HTTP_409_CONFLICT)
        return Response(DigitalIDSerializer(card).data)


class DigitalIDAdminViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = DigitalID.objects.select_related("user", "photo", "issued_by")
    serializer_class = DigitalIDSerializer
    permission_classes = [HasAccessPermission]
    permission_code = "idcards.issue"
    filterset_fields = ("status",)
    search_fields = ("card_number", "user__email", "user__first_name", "user__last_name")

    @action(detail=True, methods=["post"], permission_code="idcards.revoke")
    @transaction.atomic
    def revoke(self, request, pk=None):
        card = DigitalID.objects.select_for_update().get(pk=pk)
        reason = str(request.data.get("reason", "")).strip()
        if not reason:
            raise ValidationError({"reason": "A revocation reason is required."})
        if card.status != DigitalID.Status.ACTIVE:
            raise ValidationError("Only an active digital ID can be revoked.")
        card.status = DigitalID.Status.REVOKED
        card.revoked_at = timezone.now()
        card.revoked_by = request.user
        card.revoke_reason = reason
        card.save(update_fields=["status", "revoked_at", "revoked_by", "revoke_reason", "updated_at"])
        record_audit(request, "identity.card.revoke", card)
        return Response(self.get_serializer(card).data)


class DigitalIDQRView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(responses={(200, "image/png"): OpenApiTypes.BINARY})
    def get(self, request, pk):
        card = DigitalID.objects.select_related("user").filter(pk=pk).first()
        if not card:
            raise ValidationError("Digital ID not found.")
        codes = user_permission_codes(request.user)
        if request.user != card.user and not request.user.is_superuser and "*" not in codes and "idcards.issue" not in codes:
            raise PermissionDenied("You cannot render this digital ID.")
        token = digital_id_token(card)
        if not token:
            raise ValidationError("Digital ID token could not be decrypted.")
        image = qrcode.make(f"HGA-ID:{token}")
        output = io.BytesIO()
        image.save(output, format="PNG")
        response = HttpResponse(output.getvalue(), content_type="image/png")
        response["Cache-Control"] = "private, no-store, max-age=0"
        return response


class GateVerifyView(APIView):
    permission_classes = [HasAccessPermission]
    permission_code = "idcards.verify_gate"
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "gate_verify"

    @extend_schema(request=GateVerifySerializer, responses=OpenApiTypes.OBJECT)
    def post(self, request):
        payload = GateVerifySerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        raw = payload.validated_data["token"].removeprefix("HGA-ID:")
        card = DigitalID.objects.select_related("user", "photo").filter(
            token_hash=hashlib.sha256(raw.encode()).hexdigest(),
        ).first()
        outcome, reason = "invalid", "Credential not recognized"
        valid = False
        if card:
            if card.status != DigitalID.Status.ACTIVE:
                reason = "Credential revoked or replaced"
            elif not card.valid_from <= timezone.localdate() <= card.valid_until:
                reason = "Credential expired or not yet valid"
            elif card.user.account_status != User.AccountStatus.ACTIVE:
                reason = "Account is not active"
            elif card.photo.status != ProtectedPhoto.Status.APPROVED or (card.photo.expires_at and card.photo.expires_at <= timezone.now()):
                reason = "Approved photo is not valid"
            else:
                valid, outcome, reason = True, "valid", "Verified"
        IDScanEvent.objects.create(
            card=card, scanner=request.user, outcome=outcome, reason=reason,
            gate=payload.validated_data.get("gate", ""), ip_address=client_ip(request),
            user_agent=request.META.get("HTTP_USER_AGENT", "")[:500],
        )
        if not valid:
            return Response({"valid": False, "reason": reason})
        grant = signing.dumps({"photo": str(card.photo_id), "actor": request.user.pk}, salt="hga-gate-photo", compress=True)
        roles = list(card.user.role_links.filter(is_active=True).values_list("role__name", flat=True))
        return Response({
            "valid": True, "reason": reason, "card_number": card.card_number,
            "name": card.user.get_full_name(), "roles": roles,
            "valid_until": card.valid_until,
            "photo_url": f"/api/backend/identity/photos/{card.photo_id}/content/?grant={grant}",
        })


# Imported last to keep endpoint definitions focused.
from django.db import models
