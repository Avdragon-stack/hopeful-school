"""Encryption helpers for sensitive identifiers.

Production must supply SENSITIVE_DATA_KEY as a URL-safe Fernet key. Development derives
one from Django's secret to keep local setup approachable; rotating that secret requires
an explicit data migration.
"""
import base64
import hashlib
from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


def _fernet() -> Fernet:
    configured = settings.SENSITIVE_DATA_KEY
    if configured:
        key = configured.encode()
    elif settings.DEBUG:
        key = base64.urlsafe_b64encode(hashlib.sha256(settings.SECRET_KEY.encode()).digest())
    else:
        raise ImproperlyConfigured("SENSITIVE_DATA_KEY is required when DEBUG=false")
    return Fernet(key)


def encrypt_value(value: str) -> str:
    return _fernet().encrypt(value.strip().encode()).decode() if value else ""


def decrypt_value(value: str) -> str:
    if not value:
        return ""
    try:
        return _fernet().decrypt(value.encode()).decode()
    except InvalidToken:
        return ""


def encrypt_bytes(value: bytes) -> bytes:
    return _fernet().encrypt(value) if value else b""


def decrypt_bytes(value: bytes) -> bytes:
    if not value:
        return b""
    try:
        return _fernet().decrypt(bytes(value))
    except InvalidToken:
        return b""
