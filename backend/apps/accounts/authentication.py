from django.utils import timezone
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication
from drf_spectacular.contrib.rest_framework_simplejwt import SimpleJWTScheme

from .models import LoginSession


class SessionJWTScheme(SimpleJWTScheme):
    target_class = "apps.accounts.authentication.SessionJWTAuthentication"


class SessionJWTAuthentication(JWTAuthentication):
    """Authenticate JWT access tokens only while their tracked login session is active."""

    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        session_id = validated_token.get("sid")
        if not session_id:
            raise AuthenticationFailed("This session has ended.", code="session_revoked")
        session_active = LoginSession.objects.filter(
            pk=session_id,
            user=user,
            revoked_at__isnull=True,
            expires_at__gt=timezone.now(),
        ).exists()
        if not session_active:
            raise AuthenticationFailed("This session has ended.", code="session_revoked")
        return user
