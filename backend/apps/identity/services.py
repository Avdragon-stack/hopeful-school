import base64
import hashlib
import io
import json
import secrets
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal

from PIL import Image, UnidentifiedImageError
from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import APIException, ValidationError

from apps.accounts.models import User
from apps.core.encryption import decrypt_value, encrypt_bytes, encrypt_value
from .models import ConsentDocument, DigitalID, GuardianConsent, IDCardHistory, LivenessCheck, ProtectedPhoto


class LivenessUnavailable(APIException):
    status_code = 503
    default_code = "liveness_unavailable"
    default_detail = "Production liveness verification is not configured. Capture cannot continue."


@dataclass(frozen=True)
class LivenessResult:
    provider: str
    reference: str
    result: str
    score: Decimal | None
    production_grade: bool
    evidence: dict
    failure_code: str = ""


def liveness_provider_status() -> dict:
    provider = settings.LIVENESS_PROVIDER
    development = provider == "development" and settings.DEBUG and settings.ALLOW_DEVELOPMENT_LIVENESS
    return {
        "provider": provider if provider != "unconfigured" else "",
        "available": development,
        "production_ready": False,
        "development_mode": development,
    }


def perform_liveness(*, image_bytes: bytes, challenge: list[str], challenge_evidence: dict) -> LivenessResult:
    status = liveness_provider_status()
    if not status["available"]:
        raise LivenessUnavailable()
    completed = challenge_evidence.get("completed", [])
    if completed != challenge:
        return LivenessResult(
            provider="development", reference=f"dev-{secrets.token_hex(12)}",
            result=LivenessCheck.Result.INCONCLUSIVE, score=Decimal("0"), production_grade=False,
            evidence={"mode": "development_only", "challenge_match": False}, failure_code="challenge_incomplete",
        )
    # This adapter exists only for local automated/mobile UI testing. It validates
    # no biometric signal and is explicitly marked non-production everywhere.
    return LivenessResult(
        provider="development", reference=f"dev-{secrets.token_hex(12)}",
        result=LivenessCheck.Result.PASSED, score=Decimal("1"), production_grade=False,
        evidence={"mode": "development_only", "challenge_match": True, "biometric_liveness": False},
    )


def decode_capture(data_url: str) -> tuple[bytes, str, int, int, dict]:
    if not isinstance(data_url, str) or "," not in data_url:
        raise ValidationError({"image": "A live camera JPEG or PNG capture is required."})
    header, encoded = data_url.split(",", 1)
    mime = "image/jpeg" if header == "data:image/jpeg;base64" else "image/png" if header == "data:image/png;base64" else ""
    if not mime:
        raise ValidationError({"image": "Only live camera JPEG or PNG captures are accepted."})
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, TypeError) as exc:
        raise ValidationError({"image": "The camera capture is not valid base64 data."}) from exc
    if not 20_000 <= len(raw) <= 5 * 1024 * 1024:
        raise ValidationError({"image": "The camera capture must be between 20 KB and 5 MB."})
    try:
        with Image.open(io.BytesIO(raw)) as image:
            image.verify()
        with Image.open(io.BytesIO(raw)) as image:
            width, height = image.size
            actual = image.format
    except (UnidentifiedImageError, OSError) as exc:
        raise ValidationError({"image": "The camera capture is not a valid image."}) from exc
    expected = "JPEG" if mime == "image/jpeg" else "PNG"
    if actual != expected:
        raise ValidationError({"image": "The declared image type does not match its content."})
    if width < 320 or height < 320 or width > 4096 or height > 4096:
        raise ValidationError({"image": "Capture resolution must be between 320 and 4096 pixels per side."})
    quality = {"resolution_ok": True, "content_validated": True, "one_face": "provider_required"}
    return raw, mime, width, height, quality


def user_is_minor(user: User) -> bool:
    profile = getattr(user, "account_profile", None)
    if profile and profile.date_of_birth:
        return profile.is_minor
    student = getattr(user, "student_profile", None)
    if student and student.date_of_birth:
        today = timezone.localdate()
        dob = student.date_of_birth
        return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day)) < 18
    return False


def latest_consent(user: User):
    return GuardianConsent.objects.filter(
        subject=user,
        document__purpose=ConsentDocument.Purpose.PROTECTED_PHOTO,
        document__is_active=True,
        document__effective_from__lte=timezone.now(),
    ).filter(
        models.Q(document__effective_until__isnull=True) | models.Q(document__effective_until__gt=timezone.now())
    ).select_related("guardian", "document").order_by("-signed_at", "-created_at").first()


def has_valid_guardian_consent(user: User) -> bool:
    if not user_is_minor(user):
        return True
    consent = latest_consent(user)
    return bool(consent and consent.decision == GuardianConsent.Decision.GRANTED and consent.document_text_hash == consent.document.text_hash)


def is_linked_guardian(guardian: User, subject: User) -> bool:
    try:
        student = subject.student_profile
        guardian_profile = guardian.guardian_profile
    except (AttributeError, ObjectDoesNotExist):
        return False
    return student.guardian_links.filter(guardian=guardian_profile).exists()


def new_card_number() -> str:
    year = timezone.localdate().year
    while True:
        value = f"HGA-CARD-{year}-{secrets.randbelow(10**8):08d}"
        if not DigitalID.objects.filter(card_number=value).exists():
            return value


@transaction.atomic
def issue_digital_id(
    user: User, photo: ProtectedPhoto, issued_by: User,
    *, replacement_reason: str = "Newly approved protected photo",
) -> DigitalID:
    now = timezone.now()
    previous = DigitalID.objects.select_for_update().filter(
        user=user, status=DigitalID.Status.ACTIVE,
    ).first()
    if previous:
        previous.status = DigitalID.Status.REPLACED
        previous.revoked_at = now
        previous.revoked_by = issued_by
        previous.revoke_reason = replacement_reason
        previous.save(update_fields=["status", "revoked_at", "revoked_by", "revoke_reason", "updated_at"])
        IDCardHistory.objects.create(
            card=previous, action=IDCardHistory.Action.REPLACED,
            actor=issued_by, reason=replacement_reason,
        )
    raw = secrets.token_urlsafe(32)
    card = DigitalID.objects.create(
        user=user, photo=photo, card_number=new_card_number(),
        token_hash=hashlib.sha256(raw.encode()).hexdigest(), token_encrypted=encrypt_value(raw),
        valid_from=timezone.localdate(), valid_until=timezone.localdate() + timedelta(days=365),
        issued_by=issued_by, replacement_of=previous, replacement_reason=replacement_reason if previous else "",
    )
    IDCardHistory.objects.create(
        card=card, action=IDCardHistory.Action.ISSUED,
        actor=issued_by, reason=replacement_reason if previous else "Initial issue",
    )
    return card


def digital_id_token(card: DigitalID) -> str:
    return decrypt_value(card.token_encrypted)


# Import below keeps model helpers above readable and avoids a circular import in type checking.
from django.db import models
