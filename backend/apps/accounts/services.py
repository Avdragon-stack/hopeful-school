import hashlib
import secrets
from datetime import datetime, timezone as dt_timezone
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import json

import jwt
import pyotp
from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import AuthenticationFailed, ValidationError
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from apps.core.encryption import decrypt_value, encrypt_value
from apps.core.services import client_ip
from .models import (
    LoginSession, OAuthIdentity, TwoFactorChallenge, TwoFactorMethod, User,
    VerificationToken,
)


def hash_value(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def create_verification_token(user: User, purpose: str, minutes: int) -> str:
    VerificationToken.objects.filter(user=user, purpose=purpose, consumed_at__isnull=True).update(consumed_at=timezone.now())
    raw = secrets.token_urlsafe(40)
    VerificationToken.objects.create(
        user=user, purpose=purpose, token_hash=VerificationToken.digest(raw),
        expires_at=VerificationToken.expiry(minutes),
    )
    return raw


@transaction.atomic
def consume_verification_token(raw: str, purpose: str) -> User:
    token = VerificationToken.objects.select_for_update().select_related("user").filter(
        token_hash=VerificationToken.digest(raw), purpose=purpose, consumed_at__isnull=True,
    ).first()
    if not token or token.expires_at <= timezone.now():
        field_name = VerificationToken._meta.get_field("token_hash").name.removesuffix("_hash")
        raise ValidationError({field_name: "This link is invalid or has expired."}, code="invalid_token")
    token.consumed_at = timezone.now()
    token.save(update_fields=["consumed_at", "updated_at"])
    return token.user


def send_verification_email(user: User, raw_token: str) -> None:
    url = f"{settings.FRONTEND_URL.rstrip('/')}/verify-email?{urlencode({'token': raw_token})}"
    send_mail(
        "Verify your Hopeful Generation Academy account",
        f"Welcome to Hopeful Generation Academy. Verify your email using this one-time link:\n\n{url}\n\nThe link expires in 24 hours. If you did not create this account, ignore this message.",
        settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=False,
    )


def send_password_reset_email(user: User, raw_token: str) -> None:
    url = f"{settings.FRONTEND_URL.rstrip('/')}/reset-password?{urlencode({'token': raw_token})}"
    send_mail(
        "Reset your Hopeful Generation Academy password",
        f"Use this one-time link to reset your password:\n\n{url}\n\nThe link expires in 30 minutes. If you did not request this, no action is required.",
        settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=False,
    )


def _device_name(user_agent: str) -> str:
    value = user_agent.lower()
    platform = "Mobile" if any(x in value for x in ("android", "iphone", "mobile")) else "Computer"
    browser = "Chrome" if "chrome" in value else "Safari" if "safari" in value else "Firefox" if "firefox" in value else "Browser"
    return f"{browser} on {platform}"


def issue_token_pair(user: User, request, provider: str = "password") -> dict[str, str]:
    if not user.is_active or user.account_status in {User.AccountStatus.SUSPENDED, User.AccountStatus.DELETED, User.AccountStatus.REJECTED}:
        raise AuthenticationFailed("This account cannot sign in. Contact the school administrator.", code="account_unavailable")
    refresh = RefreshToken.for_user(user)
    refresh["account_status"] = user.account_status
    refresh["email"] = user.email
    jti = str(refresh["jti"])
    expires_at = datetime.fromtimestamp(int(refresh["exp"]), tz=dt_timezone.utc)
    agent = request.META.get("HTTP_USER_AGENT", "")[:500]
    session = LoginSession.objects.create(
        user=user, refresh_jti_hash=hash_value(jti), provider=provider,
        ip_address=client_ip(request), user_agent=agent, device_name=_device_name(agent),
        expires_at=expires_at,
    )
    # Bind every access token to a server-side session so logout, password reset,
    # suspension, and logout-all invalidate access immediately rather than only
    # after the short JWT lifetime expires.
    refresh["sid"] = str(session.pk)
    return {"refresh": str(refresh), "access": str(refresh.access_token)}


def revoke_refresh_token(raw_token: str, reason: str = "logout") -> None:
    token = RefreshToken(raw_token)
    jti = str(token["jti"])
    token.blacklist()
    LoginSession.objects.filter(refresh_jti_hash=hash_value(jti), revoked_at__isnull=True).update(
        revoked_at=timezone.now(), revoke_reason=reason,
    )


def revoke_all_sessions(user: User, reason: str = "logout_all") -> int:
    count = 0
    for outstanding in OutstandingToken.objects.filter(user=user):
        _, created = BlacklistedToken.objects.get_or_create(token=outstanding)
        count += int(created)
    LoginSession.objects.filter(user=user, revoked_at__isnull=True).update(revoked_at=timezone.now(), revoke_reason=reason)
    return count


def create_two_factor_challenge(user: User, request, provider: str) -> str:
    TwoFactorChallenge.objects.filter(user=user, consumed_at__isnull=True).update(consumed_at=timezone.now())
    raw = secrets.token_urlsafe(36)
    TwoFactorChallenge.objects.create(
        user=user, token_hash=hash_value(raw), provider=provider,
        expires_at=timezone.now() + timezone.timedelta(minutes=5),
        ip_address=client_ip(request), user_agent=request.META.get("HTTP_USER_AGENT", "")[:500],
    )
    return raw


@transaction.atomic
def verify_two_factor_challenge(raw_challenge: str, code: str, request) -> tuple[User, str]:
    challenge = TwoFactorChallenge.objects.select_for_update().select_related("user").filter(
        token_hash=hash_value(raw_challenge), consumed_at__isnull=True,
    ).first()
    if not challenge or challenge.expires_at <= timezone.now():
        raise AuthenticationFailed("The two-factor challenge expired. Sign in again.", code="challenge_expired")
    if challenge.attempts >= 5:
        raise AuthenticationFailed("Too many invalid codes. Sign in again.", code="challenge_locked")
    challenge.attempts += 1
    challenge.save(update_fields=["attempts", "updated_at"])
    method = TwoFactorMethod.objects.filter(user=challenge.user, confirmed_at__isnull=False).first()
    if not method:
        raise AuthenticationFailed("Two-factor authentication is not configured correctly.", code="two_factor_unavailable")
    normalized_code = code.strip().upper()
    totp = pyotp.TOTP(decrypt_value(method.secret_encrypted))
    counter = int(timezone.now().timestamp()) // totp.interval
    valid_totp = normalized_code.isdigit() and totp.verify(normalized_code, valid_window=1)
    recovery_hash = hash_value(normalized_code)
    valid_recovery = any(
        secrets.compare_digest(recovery_hash, stored_hash)
        for stored_hash in method.recovery_code_hashes
    )
    if valid_totp and counter > method.last_used_counter:
        method.last_used_counter = counter
        method.save(update_fields=["last_used_counter", "updated_at"])
    elif valid_recovery:
        method.recovery_code_hashes = [
            stored_hash for stored_hash in method.recovery_code_hashes
            if not secrets.compare_digest(recovery_hash, stored_hash)
        ]
        method.save(update_fields=["recovery_code_hashes", "updated_at"])
    else:
        raise AuthenticationFailed("The authentication code is invalid or already used.", code="invalid_two_factor_code")
    challenge.consumed_at = timezone.now()
    challenge.save(update_fields=["consumed_at", "updated_at"])
    return challenge.user, challenge.provider


def begin_two_factor_setup(user: User) -> tuple[str, str]:
    secret = pyotp.random_base32()
    method, _ = TwoFactorMethod.objects.update_or_create(
        user=user,
        defaults={"secret_encrypted": encrypt_value(secret), "confirmed_at": None, "last_used_counter": -1, "recovery_code_hashes": []},
    )
    uri = pyotp.TOTP(secret).provisioning_uri(name=user.email, issuer_name="Hopeful Generation Academy")
    return secret, uri


def confirm_two_factor_setup(user: User, code: str) -> list[str]:
    method = TwoFactorMethod.objects.filter(user=user, confirmed_at__isnull=True).first()
    if not method or not pyotp.TOTP(decrypt_value(method.secret_encrypted)).verify(code, valid_window=1):
        raise ValidationError({"code": "The authentication code is invalid."})
    recovery_codes = [secrets.token_hex(5).upper() for _ in range(8)]
    method.confirmed_at = timezone.now()
    method.recovery_code_hashes = [hash_value(code) for code in recovery_codes]
    method.save(update_fields=["confirmed_at", "recovery_code_hashes", "updated_at"])
    user.two_factor_enabled = True
    user.save(update_fields=["two_factor_enabled"])
    return recovery_codes


def exchange_google_code(*, code: str, code_verifier: str, redirect_uri: str, expected_nonce: str) -> dict:
    if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
        raise AuthenticationFailed("Google sign-in is not configured.", code="google_not_configured")
    if redirect_uri not in settings.GOOGLE_REDIRECT_URIS:
        raise AuthenticationFailed("Google callback URL is not approved.", code="google_redirect_uri_rejected")
    payload = urlencode({
        "code": code, "client_id": settings.GOOGLE_CLIENT_ID, "client_secret": settings.GOOGLE_CLIENT_SECRET,
        "redirect_uri": redirect_uri, "grant_type": "authorization_code", "code_verifier": code_verifier,
    }).encode()
    request = Request("https://oauth2.googleapis.com/token", data=payload, headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        # The URL is a fixed HTTPS Google endpoint, never request-controlled.
        with urlopen(request, timeout=10) as response:  # nosec B310
            raw_response = response.read(1_000_001)
            if len(raw_response) > 1_000_000:
                raise ValueError("Google token response exceeded the safe limit")
            token_data = json.loads(raw_response.decode())
    except Exception as exc:
        raise AuthenticationFailed("Google could not complete sign-in.", code="google_exchange_failed") from exc
    id_token = token_data.get("id_token")
    if not id_token:
        raise AuthenticationFailed("Google did not return an identity token.", code="google_missing_id_token")
    try:
        jwks = jwt.PyJWKClient("https://www.googleapis.com/oauth2/v3/certs", cache_jwk_set=True, lifespan=3600)
        signing_key = jwks.get_signing_key_from_jwt(id_token)
        claims = jwt.decode(
            id_token, signing_key.key, algorithms=["RS256"], audience=settings.GOOGLE_CLIENT_ID,
            issuer=["https://accounts.google.com", "accounts.google.com"],
            options={"require": ["exp", "iat", "iss", "aud", "sub", "email"]},
        )
    except Exception as exc:
        raise AuthenticationFailed("Google identity validation failed.", code="google_invalid_id_token") from exc
    if not secrets.compare_digest(str(claims.get("nonce", "")), expected_nonce):
        raise AuthenticationFailed("Google sign-in nonce validation failed.", code="google_invalid_nonce")
    if claims.get("email_verified") is not True:
        raise AuthenticationFailed("The Google email address is not verified.", code="google_email_unverified")
    return claims


@transaction.atomic
def resolve_google_user(claims: dict) -> User:
    subject = str(claims["sub"])
    identity = OAuthIdentity.objects.select_related("user").filter(provider="google", subject=subject).first()
    if identity:
        identity.last_login_at = timezone.now()
        identity.save(update_fields=["last_login_at", "updated_at"])
        return identity.user
    email = str(claims["email"]).strip().lower()
    user = User.objects.filter(email__iexact=email).first()
    if not user:
        username = f"google-{subject[:24]}-{secrets.token_hex(3)}"
        user = User.objects.create_user(
            username=username, email=email, first_name=str(claims.get("given_name", ""))[:150],
            last_name=str(claims.get("family_name", ""))[:150], account_status=User.AccountStatus.ONBOARDING,
            email_verified_at=timezone.now(),
        )
        user.set_unusable_password()
        user.save(update_fields=["password"])
    elif not user.email_verified_at:
        user.email_verified_at = timezone.now()
        if user.account_status == User.AccountStatus.PENDING_EMAIL:
            user.account_status = User.AccountStatus.ONBOARDING
        user.save(update_fields=["email_verified_at", "account_status"])
    if OAuthIdentity.objects.filter(user=user, provider="google").exists():
        raise AuthenticationFailed("This account is linked to a different Google identity.", code="google_link_conflict")
    OAuthIdentity.objects.create(
        user=user, provider="google", subject=subject, email_at_provider=email,
        last_login_at=timezone.now(), metadata={"hosted_domain": claims.get("hd", "")},
    )
    return user
