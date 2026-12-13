from datetime import timedelta
from pathlib import Path
import os
import dj_database_url
from cryptography.fernet import Fernet
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR.parent / ".env")

DEVELOPMENT_SECRET_SENTINEL = "-".join(("unsafe", "development", "key", "change", "me"))
PUBLIC_ACTION_HOURLY_RATE = "/".join(("5", "hour"))
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", DEVELOPMENT_SECRET_SENTINEL)
DEBUG = os.getenv("DJANGO_DEBUG", "false").lower() == "true"
ALLOWED_HOSTS = list(dict.fromkeys([x.strip() for x in os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,testserver").split(",") if x.strip()] + ["localhost", "127.0.0.1"]))
CSRF_TRUSTED_ORIGINS = [x.strip() for x in os.getenv("CSRF_TRUSTED_ORIGINS", "http://localhost:3000").split(",") if x.strip()]
CORS_ALLOWED_ORIGINS = [x.strip() for x in os.getenv("CORS_ALLOWED_ORIGINS", "http://localhost:3000").split(",") if x.strip()]

INSTALLED_APPS = [
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles",
    "rest_framework", "rest_framework_simplejwt.token_blacklist", "corsheaders",
    "django_filters", "drf_spectacular",
    "apps.core", "apps.accounts", "apps.identity", "apps.students", "apps.academics",
    "apps.attendance", "apps.finance", "apps.communications", "apps.operations",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.core.middleware.RequestIDMiddleware",
]
ROOT_URLCONF = "config.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [], "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request", "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

DATABASES = {"default": dj_database_url.config(
    default=os.getenv("DATABASE_URL", "postgresql://hga_school:hga_school@localhost:5432/hga_school"),
    conn_max_age=60, conn_health_checks=True,
)}
AUTH_USER_MODEL = "accounts.User"
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LANGUAGE_CODE = "en"
LANGUAGES = [("en", "English"), ("am", "Amharic")]
TIME_ZONE = "Africa/Addis_Ababa"
USE_I18N = True
USE_TZ = True
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"
PRIVATE_MEDIA_ROOT = Path(os.getenv("PRIVATE_MEDIA_ROOT", str(BASE_DIR / "private_media")))
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ("apps.accounts.authentication.SessionJWTAuthentication",),
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
    "DEFAULT_PAGINATION_CLASS": "apps.core.pagination.SafePageNumberPagination",
    "PAGE_SIZE": 25,
    "DEFAULT_FILTER_BACKENDS": ("django_filters.rest_framework.DjangoFilterBackend", "rest_framework.filters.SearchFilter", "rest_framework.filters.OrderingFilter"),
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "apps.core.exceptions.api_exception_handler",
    "DEFAULT_THROTTLE_CLASSES": ("rest_framework.throttling.AnonRateThrottle", "rest_framework.throttling.UserRateThrottle"),
    "DEFAULT_THROTTLE_RATES": {
        "anon": "60/minute", "user": "600/minute", "login": "8/minute",
        "signup": PUBLIC_ACTION_HOURLY_RATE,
        "password_reset": PUBLIC_ACTION_HOURLY_RATE, "verification": "10/hour", "oauth": "10/minute",
        "capture": "10/hour", "gate_verify": "120/minute", "payment_webhook": "300/minute",
        "public_admission": "10/hour", "public_admission_status": "30/hour",
    },
    # Count only proxies controlled by the deployment. With zero, DRF ignores
    # spoofable forwarding headers and uses the direct peer address.
    "NUM_PROXIES": int(os.getenv("TRUSTED_PROXY_COUNT", "0")),
}
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=int(os.getenv("JWT_ACCESS_MINUTES", "15"))),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=int(os.getenv("JWT_REFRESH_DAYS", "7"))),
    "ROTATE_REFRESH_TOKENS": True, "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True, "SIGNING_KEY": SECRET_KEY,
    "AUTH_HEADER_TYPES": ("Bearer",),
}
SPECTACULAR_SETTINGS = {
    "TITLE": "Hopeful Generation Academy API", "DESCRIPTION": "Secure school identity, fees and management API",
    "VERSION": "1.0.0", "SERVE_INCLUDE_SCHEMA": False,
    "SECURITY": [{"jwtAuth": []}],
    "ENUM_NAME_OVERRIDES": {
        "LanguageEnum": [("en", "English"), ("am", "Amharic")],
        "AttendanceStatusEnum": [
            ("present", "Present"), ("absent", "Absent"),
            ("late", "Late"), ("excused", "Excused"),
        ],
        "AdmissionStreamEnum": [
            ("general", "General"), ("natural_science", "Natural Science"),
            ("social_science", "Social Science"),
        ],
    },
}

FILE_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 12 * 1024 * 1024
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = False
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_SSL_REDIRECT = os.getenv("SECURE_SSL_REDIRECT", "false").lower() == "true"
SECURE_HSTS_SECONDS = int(os.getenv("SECURE_HSTS_SECONDS", "0"))
SECURE_HSTS_INCLUDE_SUBDOMAINS = bool(SECURE_HSTS_SECONDS)
SECURE_HSTS_PRELOAD = os.getenv("SECURE_HSTS_PRELOAD", "false").lower() == "true"
if os.getenv("TRUST_PROXY_SSL_HEADER", "false").lower() == "true":
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SENSITIVE_DATA_KEY = os.getenv("SENSITIVE_DATA_KEY", "")
if not DEBUG and os.getenv("DJANGO_SETTINGS_MODULE") != "config.settings_test":
    if SECRET_KEY == DEVELOPMENT_SECRET_SENTINEL or len(SECRET_KEY) < 50:
        raise ImproperlyConfigured("Production requires a unique DJANGO_SECRET_KEY of at least 50 characters.")
    if not SENSITIVE_DATA_KEY:
        raise ImproperlyConfigured("Production requires SENSITIVE_DATA_KEY.")
    try:
        Fernet(SENSITIVE_DATA_KEY.encode())
    except (TypeError, ValueError) as exc:
        raise ImproperlyConfigured("SENSITIVE_DATA_KEY must be a valid Fernet key.") from exc
    configured_hosts = [item.strip() for item in os.getenv("DJANGO_ALLOWED_HOSTS", "").split(",") if item.strip()]
    if not configured_hosts:
        raise ImproperlyConfigured("Production requires explicit DJANGO_ALLOWED_HOSTS.")
    for setting_name, values in (
        ("FRONTEND_URL", [os.getenv("FRONTEND_URL", "")]),
        ("PUBLIC_API_URL", [os.getenv("PUBLIC_API_URL", "")]),
        ("CSRF_TRUSTED_ORIGINS", CSRF_TRUSTED_ORIGINS),
        ("CORS_ALLOWED_ORIGINS", CORS_ALLOWED_ORIGINS),
    ):
        if not values or any(not value.startswith("https://") for value in values):
            raise ImproperlyConfigured(f"Production {setting_name} values must use HTTPS.")
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "Hopeful Generation Academy <noreply@example.edu.et>")
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:3000")
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "")
GOOGLE_REDIRECT_URIS = [
    value.strip() for value in os.getenv(
        "GOOGLE_REDIRECT_URIS", f"{FRONTEND_URL.rstrip('/')}/api/auth/google/callback"
    ).split(",") if value.strip()
]
LIVENESS_PROVIDER = os.getenv("LIVENESS_PROVIDER", "unconfigured").lower()
ALLOW_DEVELOPMENT_LIVENESS = os.getenv("ALLOW_DEVELOPMENT_LIVENESS", "false").lower() == "true"
REQUIRE_PRODUCTION_LIVENESS = os.getenv("REQUIRE_PRODUCTION_LIVENESS", "true" if not DEBUG else "false").lower() == "true"
REQUIRE_APPROVED_PHOTO_FOR_PORTAL = os.getenv("REQUIRE_APPROVED_PHOTO_FOR_PORTAL", "true" if not DEBUG else "false").lower() == "true"
REQUIRE_PRIVILEGED_MFA = os.getenv("REQUIRE_PRIVILEGED_MFA", "true" if not DEBUG else "false").lower() == "true"
PUBLIC_API_URL = os.getenv("PUBLIC_API_URL", "http://localhost:8000/api/v1").rstrip("/")
for _provider_prefix in ("TELEBIRR", "CBE_BIRR", "AWASH", "CHAPA"):
    for _suffix in ("API_KEY", "AUTH_SCHEME", "MERCHANT_ID", "INITIATE_URL", "VERIFY_URL_TEMPLATE", "WEBHOOK_SECRET", "SIGNATURE_HEADER", "SUCCESS_STATUSES"):
        globals()[f"{_provider_prefix}_{_suffix}"] = os.getenv(f"{_provider_prefix}_{_suffix}", "")
EMAIL_BACKEND = os.getenv("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend" if DEBUG else "django.core.mail.backends.smtp.EmailBackend")
EMAIL_HOST = os.getenv("EMAIL_HOST", "localhost")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = os.getenv("EMAIL_USE_TLS", "true").lower() == "true"
