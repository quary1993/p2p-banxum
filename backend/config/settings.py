"""Django settings for the BANXUM modular monolith."""

# IP of Webby-Soft SRL.

from __future__ import annotations

import os
from pathlib import Path

import environ

from backend.config.deploy_safety import DEV_SECRET_KEY, require_non_local_secrets

BASE_DIR = Path(__file__).resolve().parents[2]

env = environ.Env(
    DJANGO_ALLOWED_HOSTS=(list[str], ["localhost", "127.0.0.1", "0.0.0.0"]),
)
# A declared non-local process must use only its injected environment. Otherwise a
# repository .env can silently replace secure staging defaults with local debug,
# cookie, and proxy settings. Local development still loads the convenience file.
declared_environment = os.environ.get("ENVIRONMENT", "local").strip().lower()
if declared_environment == "local":
    environ.Env.read_env(BASE_DIR / ".env")

ENVIRONMENT = env("ENVIRONMENT", default="local")
# Only local development may run with development defaults. Every other environment
# (staging, production, anything else) gets the safe defaults below and refuses to
# start without its own secrets (audit A-51).
IS_LOCAL = str(ENVIRONMENT).strip().lower() == "local"
IS_PRODUCTION = ENVIRONMENT == "production"
SECRET_KEY = env("DJANGO_SECRET_KEY", default=DEV_SECRET_KEY if IS_LOCAL else "")

DEBUG = env.bool("DJANGO_DEBUG", default=IS_LOCAL)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])

PLATFORM_BRAND_NAME = env("PLATFORM_BRAND_NAME", default="BANXUM")
LEGAL_OPERATOR_NAME = env("LEGAL_OPERATOR_NAME", default="Garanta Finanzgruppe AG")
# Email addresses by category. Today every category is hq@banxum.com (CONTACT_EMAIL_DEFAULT);
# set a category's variable when it gets its own mailbox. The frontend has the same categories
# for the addresses it shows (frontend/src/contactEmails.ts, VITE_EMAIL_*).
CONTACT_EMAIL_DEFAULT = env("CONTACT_EMAIL_DEFAULT", default="hq@banxum.com")
# The support address named in emails to investors ("If you need help, contact ...").
SUPPORT_EMAIL = env("SUPPORT_EMAIL", default="") or CONTACT_EMAIL_DEFAULT
OPERATIONS_ALERT_EMAIL = env("OPERATIONS_ALERT_EMAIL", default="") or CONTACT_EMAIL_DEFAULT
# Audit step 7: a necessary compliance review emails this address (empty: the operations address).
COMPLIANCE_ALERT_EMAIL = env("COMPLIANCE_ALERT_EMAIL", default="")
# The public site forms (For borrowers, For loan originators, Contact) send one email to
# this address. Nothing is sent to the person who filled the form (COMMS-DEC-009).
PUBLIC_ENQUIRY_EMAIL = env("PUBLIC_ENQUIRY_EMAIL", default="") or CONTACT_EMAIL_DEFAULT
PUBLIC_APP_BASE_URL = env("PUBLIC_APP_BASE_URL", default="http://localhost:5173")
# Where emails load their public images (the logo). Blank uses PUBLIC_APP_BASE_URL, whose
# web server serves frontend/public (for example /brand/banxum-email-logo.png).
EMAIL_ASSET_BASE_URL = env("EMAIL_ASSET_BASE_URL", default="")
# The Django admin has a password-only login (no authenticator code, no throttle), so it
# is never mounted outside local development, whatever the variable says (audit A-52).
DJANGO_ADMIN_ENABLED = IS_LOCAL and env.bool("DJANGO_ADMIN_ENABLED", default=True)
API_DOCS_ENABLED = env.bool("API_DOCS_ENABLED", default=ENVIRONMENT == "local")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "drf_spectacular",
    "backend.apps.platform_core",
    "backend.apps.accounts_auth",
    "backend.apps.kyc_compliance",
    "backend.apps.entities",
    "backend.apps.loans",
    "backend.apps.marketplace_primary",
    "backend.apps.originator_claims",
    "backend.apps.holdings",
    "backend.apps.ledger",
    "backend.apps.servicing",
    "backend.apps.secondary_market",
    "backend.apps.fx",
    "backend.apps.documents",
    "backend.apps.communications",
    "backend.apps.reporting",
    "backend.apps.investor_portal",
    "backend.apps.smart_invest",
    "backend.apps.admin_ops",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "backend.apps.platform_core.middleware.SoftwareIpNoticeMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "backend.apps.platform_core.middleware.QaEnvironmentGuardMiddleware",
    "backend.apps.platform_core.middleware.requested_email_middleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "backend.apps.accounts_auth.middleware.SessionLifetimeMiddleware",
    "backend.apps.accounts_auth.middleware.UserSessionMiddleware",
    "backend.apps.platform_core.middleware.RejectReadonlyImpersonationWritesMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "backend.config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "backend" / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "backend.config.wsgi.application"
ASGI_APPLICATION = "backend.config.asgi.application"

DATABASE_URL = env("DATABASE_URL", default="")
if DATABASE_URL:
    DATABASES = {"default": env.db("DATABASE_URL")}
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

# Debug pages and error reports mask URL/DSN settings too (they carry passwords).
DEFAULT_EXCEPTION_REPORTER_FILTER = (
    "backend.config.error_reporting.SettingsMaskingExceptionReporterFilter"
)

# 18.5 and audit S4-5: one password policy for investors and admins, on every path
# (accounts_auth.passwords: 12 to 128 characters, no forced mix of character types, not a very
# common password, not in known data breaches). No other validator is listed, so Django's own
# paths (createsuperuser, forms) cannot apply other rules.
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "backend.apps.accounts_auth.passwords.PlatformPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = env("BUSINESS_TIMEZONE", default="Europe/Zurich")
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = env("DJANGO_STATIC_ROOT", default=str(BASE_DIR / "staticfiles"))
MEDIA_URL = env("DJANGO_MEDIA_URL", default="media/")
MEDIA_ROOT = env("DJANGO_MEDIA_ROOT", default=str(BASE_DIR / "media"))
STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "accounts_auth.User"

SESSION_COOKIE_SECURE = env.bool("SESSION_COOKIE_SECURE", default=not IS_LOCAL)
CSRF_COOKIE_SECURE = env.bool("CSRF_COOKIE_SECURE", default=not IS_LOCAL)
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = env("SESSION_COOKIE_SAMESITE", default="Lax")
CSRF_COOKIE_SAMESITE = env("CSRF_COOKIE_SAMESITE", default="Lax")
# Absolute lifetime of an authenticated investor or admin session, counted from login.
# Enforced server-side by accounts_auth.middleware.SessionLifetimeMiddleware.
AUTH_SESSION_MAX_AGE_SECONDS = env.int("AUTH_SESSION_MAX_AGE_SECONDS", default=2 * 60 * 60)
# U33-DEC-25: the request header a trusted edge proxy sets with the visitor's country (two
# letters, for example "CF-IPCountry"). Empty: no approximate location is recorded or shown.
SIGN_IN_COUNTRY_HEADER = env("SIGN_IN_COUNTRY_HEADER", default="")
# Q06 (18.5): a local IP-to-city database (DB-IP Lite City or MaxMind GeoLite2 City, MMDB file,
# downloaded by operations; never in the repository). Empty or missing file: country only.
GEOIP_CITY_DB_PATH = env("GEOIP_CITY_DB_PATH", default="")
# 18.5 (D1): refuse passwords found in known breaches (Have I Been Pwned range API, k-anonymity).
AUTH_PASSWORD_BREACH_CHECK_ENABLED = env.bool(
    "AUTH_PASSWORD_BREACH_CHECK_ENABLED", default=not IS_LOCAL
)
# 18.5 (Q05): a trusted browser skips the second factor at sign-in for this many days.
AUTH_TRUSTED_DEVICE_DAYS = env.int("AUTH_TRUSTED_DEVICE_DAYS", default=30)
# TLS ends at the edge proxy (Caddy); Django sees the scheme in X-Forwarded-Proto.
SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=not IS_LOCAL)
SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=0 if IS_LOCAL else 31536000)
SECURE_HSTS_INCLUDE_SUBDOMAINS = env.bool(
    "SECURE_HSTS_INCLUDE_SUBDOMAINS",
    default=not IS_LOCAL,
)
SECURE_HSTS_PRELOAD = env.bool("SECURE_HSTS_PRELOAD", default=IS_PRODUCTION)
DJANGO_USE_X_FORWARDED_PROTO = env.bool("DJANGO_USE_X_FORWARDED_PROTO", default=not IS_LOCAL)
if DJANGO_USE_X_FORWARDED_PROTO:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
# Client IP behind reverse proxies (audit A-48). The number of proxies in front of
# Django that each append one X-Forwarded-For entry; the client address is the entry
# that many places from the right. 0 ignores X-Forwarded-For and uses the socket
# address. Deployment chain Caddy -> nginx -> gunicorn: 2. The old
# TRUST_X_FORWARDED_FOR=true maps to 1 (the rightmost entry), never the spoofable
# leftmost one.
TRUSTED_PROXY_COUNT = env.int(
    "TRUSTED_PROXY_COUNT",
    default=1 if env.bool("TRUST_X_FORWARDED_FOR", default=False) else 0,
)

REGISTRATION_TERMS_VERSION = env("REGISTRATION_TERMS_VERSION", default="registration-v1")
REGISTRATION_TERMS_HASH = env(
    "REGISTRATION_TERMS_HASH",
    default="3b0ba70e0b1d68a6acd2135c832cf114f6db2fb5c8896625c1f28f3ba7bd8dca",
)
# Fernet key for the encrypted copy of login links and codes, and the pepper of their
# digests. Required outside local development (no fallback to SECRET_KEY there).
AUTH_DELIVERY_SECRET_ENCRYPTION_KEY = env("AUTH_DELIVERY_SECRET_ENCRYPTION_KEY", default="")
AUTH_SECRET_DIGEST_PEPPER = env("AUTH_SECRET_DIGEST_PEPPER", default="")
require_non_local_secrets(
    environment="local" if IS_LOCAL else str(ENVIRONMENT),
    secret_key=SECRET_KEY,
    delivery_key=AUTH_DELIVERY_SECRET_ENCRYPTION_KEY,
    digest_pepper=AUTH_SECRET_DIGEST_PEPPER,
)
AUTH_MAGIC_LINK_COOLDOWN_SECONDS = env.int("AUTH_MAGIC_LINK_COOLDOWN_SECONDS", default=60)
AUTH_MAGIC_LINK_HOURLY_LIMIT = env.int("AUTH_MAGIC_LINK_HOURLY_LIMIT", default=5)
AUTH_MAGIC_LINK_DAILY_LIMIT = env.int("AUTH_MAGIC_LINK_DAILY_LIMIT", default=20)
# Per address (all callers together): while the last link sent to an address is
# still unused, a new one is sent only after this backoff, which doubles with each
# link sent in the last hour up to the maximum. Requests inside the backoff get the
# normal "check your inbox" answer and the last link stays valid, so nobody can lock
# the owner out (audit A-47) or flood the inbox.
AUTH_MAGIC_LINK_EMAIL_BACKOFF_SECONDS = env.int("AUTH_MAGIC_LINK_EMAIL_BACKOFF_SECONDS", default=60)
AUTH_MAGIC_LINK_EMAIL_MAX_BACKOFF_SECONDS = env.int(
    "AUTH_MAGIC_LINK_EMAIL_MAX_BACKOFF_SECONDS",
    default=600,
)
AUTH_REGISTRATION_COOLDOWN_SECONDS = env.int("AUTH_REGISTRATION_COOLDOWN_SECONDS", default=10)
AUTH_REGISTRATION_HOURLY_LIMIT = env.int("AUTH_REGISTRATION_HOURLY_LIMIT", default=20)
AUTH_REGISTRATION_DAILY_LIMIT = env.int("AUTH_REGISTRATION_DAILY_LIMIT", default=100)
AUTH_SENSITIVE_CODE_COOLDOWN_SECONDS = env.int(
    "AUTH_SENSITIVE_CODE_COOLDOWN_SECONDS",
    default=60,
)
AUTH_SENSITIVE_CODE_MAX_ATTEMPTS = env.int("AUTH_SENSITIVE_CODE_MAX_ATTEMPTS", default=3)
# 18.5: changed operation details skip the cooldown (a price that moved needs a new code at
# once), so the emails per account are capped per hour and per day (all actions together).
AUTH_SENSITIVE_CODE_HOURLY_LIMIT = env.int("AUTH_SENSITIVE_CODE_HOURLY_LIMIT", default=30)
AUTH_SENSITIVE_CODE_DAILY_LIMIT = env.int("AUTH_SENSITIVE_CODE_DAILY_LIMIT", default=100)
# Investor PIN for sensitive actions (ACC-DEC-009): this many wrong PINs in a row lock
# the PIN for AUTH_PIN_LOCK_SECONDS (real clock). A correct PIN resets the count.
AUTH_PIN_MAX_ATTEMPTS = env.int("AUTH_PIN_MAX_ATTEMPTS", default=5)
AUTH_PIN_LOCK_SECONDS = env.int("AUTH_PIN_LOCK_SECONDS", default=30 * 60)
# Request limits of the PIN endpoints (set, change, reset), per IP and per account.
AUTH_PIN_HOURLY_LIMIT = env.int("AUTH_PIN_HOURLY_LIMIT", default=20)
AUTH_PIN_DAILY_LIMIT = env.int("AUTH_PIN_DAILY_LIMIT", default=100)
PHONE_VERIFICATION_PROVIDER = env("PHONE_VERIFICATION_PROVIDER", default="mock")
TWILIO_ACCOUNT_SID = env("TWILIO_ACCOUNT_SID", default="")
TWILIO_AUTH_TOKEN = env("TWILIO_AUTH_TOKEN", default="")
TWILIO_API_KEY_SID = env("TWILIO_API_KEY_SID", default="")
TWILIO_API_KEY_SECRET = env("TWILIO_API_KEY_SECRET", default="")
TWILIO_VERIFY_SERVICE_SID = env("TWILIO_VERIFY_SERVICE_SID", default="")
TWILIO_VERIFY_CHANNEL = env("TWILIO_VERIFY_CHANNEL", default="sms")
TWILIO_TIMEOUT_SECONDS = env.int("TWILIO_TIMEOUT_SECONDS", default=10)
AUTH_PHONE_VERIFICATION_TTL_SECONDS = env.int("AUTH_PHONE_VERIFICATION_TTL_SECONDS", default=600)
AUTH_PHONE_VERIFICATION_MAX_ATTEMPTS = env.int("AUTH_PHONE_VERIFICATION_MAX_ATTEMPTS", default=3)
AUTH_PHONE_VERIFICATION_COOLDOWN_SECONDS = env.int(
    "AUTH_PHONE_VERIFICATION_COOLDOWN_SECONDS",
    default=60,
)
AUTH_PHONE_VERIFICATION_HOURLY_LIMIT = env.int("AUTH_PHONE_VERIFICATION_HOURLY_LIMIT", default=5)
AUTH_PHONE_VERIFICATION_DAILY_LIMIT = env.int("AUTH_PHONE_VERIFICATION_DAILY_LIMIT", default=20)
AUTH_PHONE_VERIFICATION_CONFIRM_HOURLY_LIMIT = env.int(
    "AUTH_PHONE_VERIFICATION_CONFIRM_HOURLY_LIMIT",
    default=10,
)
AUTH_PHONE_VERIFICATION_CONFIRM_DAILY_LIMIT = env.int(
    "AUTH_PHONE_VERIFICATION_CONFIRM_DAILY_LIMIT",
    default=50,
)
AUTH_ADMIN_LOGIN_COOLDOWN_SECONDS = env.int("AUTH_ADMIN_LOGIN_COOLDOWN_SECONDS", default=5)
AUTH_ADMIN_LOGIN_HOURLY_LIMIT = env.int("AUTH_ADMIN_LOGIN_HOURLY_LIMIT", default=20)
AUTH_ADMIN_LOGIN_DAILY_LIMIT = env.int("AUTH_ADMIN_LOGIN_DAILY_LIMIT", default=100)
# Wrong admin passwords, counted per (email, IP): the first ones are free, then each
# failure doubles the wait from the base up to the maximum (audit A-47).
AUTH_ADMIN_LOGIN_FREE_FAILURES = env.int("AUTH_ADMIN_LOGIN_FREE_FAILURES", default=5)
AUTH_ADMIN_LOGIN_BACKOFF_BASE_SECONDS = env.int(
    "AUTH_ADMIN_LOGIN_BACKOFF_BASE_SECONDS",
    default=15,
)
AUTH_ADMIN_LOGIN_BACKOFF_MAX_SECONDS = env.int(
    "AUTH_ADMIN_LOGIN_BACKOFF_MAX_SECONDS",
    default=900,
)
AUTH_ADMIN_LOGIN_CONFIRM_HOURLY_LIMIT = env.int(
    "AUTH_ADMIN_LOGIN_CONFIRM_HOURLY_LIMIT",
    default=20,
)
AUTH_ADMIN_LOGIN_CONFIRM_DAILY_LIMIT = env.int(
    "AUTH_ADMIN_LOGIN_CONFIRM_DAILY_LIMIT",
    default=100,
)
# 18.5 investor sign-in (password + second factor): request limits per IP and per (email, IP),
# and the same doubling wait as admins after repeated wrong passwords.
AUTH_SIGN_IN_HOURLY_LIMIT = env.int("AUTH_SIGN_IN_HOURLY_LIMIT", default=30)
AUTH_SIGN_IN_DAILY_LIMIT = env.int("AUTH_SIGN_IN_DAILY_LIMIT", default=200)
AUTH_SIGN_IN_FREE_FAILURES = env.int("AUTH_SIGN_IN_FREE_FAILURES", default=5)
AUTH_SIGN_IN_BACKOFF_BASE_SECONDS = env.int("AUTH_SIGN_IN_BACKOFF_BASE_SECONDS", default=15)
AUTH_SIGN_IN_BACKOFF_MAX_SECONDS = env.int("AUTH_SIGN_IN_BACKOFF_MAX_SECONDS", default=900)
AUTH_SIGN_IN_VERIFY_HOURLY_LIMIT = env.int("AUTH_SIGN_IN_VERIFY_HOURLY_LIMIT", default=30)
AUTH_SIGN_IN_VERIFY_DAILY_LIMIT = env.int("AUTH_SIGN_IN_VERIFY_DAILY_LIMIT", default=200)
# Audit S4-2: account-wide limits, from all IP addresses together (investors and admins).
# Wrong passwords: at the limit the password step answers "too many attempts" to every browser
# that never signed in to the account; a browser that did (device cookie) is not held by it.
AUTH_SIGN_IN_ACCOUNT_FAILURES_HOURLY = env.int("AUTH_SIGN_IN_ACCOUNT_FAILURES_HOURLY", default=20)
AUTH_SIGN_IN_ACCOUNT_FAILURES_DAILY = env.int("AUTH_SIGN_IN_ACCOUNT_FAILURES_DAILY", default=60)
# Wrong second-factor codes (SMS, app or recovery code) per account.
AUTH_FACTOR_ACCOUNT_FAILURES_HOURLY = env.int("AUTH_FACTOR_ACCOUNT_FAILURES_HOURLY", default=10)
AUTH_FACTOR_ACCOUNT_FAILURES_DAILY = env.int("AUTH_FACTOR_ACCOUNT_FAILURES_DAILY", default=30)
# SMS codes sent to one account (sign-in, security and phone verification together).
AUTH_SMS_ACCOUNT_HOURLY_LIMIT = env.int("AUTH_SMS_ACCOUNT_HOURLY_LIMIT", default=10)
AUTH_SMS_ACCOUNT_DAILY_LIMIT = env.int("AUTH_SMS_ACCOUNT_DAILY_LIMIT", default=30)
AUTH_PASSWORD_RESET_COOLDOWN_SECONDS = env.int("AUTH_PASSWORD_RESET_COOLDOWN_SECONDS", default=60)
AUTH_PASSWORD_RESET_HOURLY_LIMIT = env.int("AUTH_PASSWORD_RESET_HOURLY_LIMIT", default=5)
AUTH_PASSWORD_RESET_DAILY_LIMIT = env.int("AUTH_PASSWORD_RESET_DAILY_LIMIT", default=20)
AUTH_SECURITY_CHANGE_HOURLY_LIMIT = env.int("AUTH_SECURITY_CHANGE_HOURLY_LIMIT", default=20)
AUTH_SECURITY_CHANGE_DAILY_LIMIT = env.int("AUTH_SECURITY_CHANGE_DAILY_LIMIT", default=60)
GARANTA_SUPERADMIN_EMAIL = env("GARANTA_SUPERADMIN_EMAIL", default="")
GARANTA_SUPERADMIN_PASSWORD_HASH = env("GARANTA_SUPERADMIN_PASSWORD_HASH", default="")
GARANTA_SUPERADMIN_FULL_NAME = env("GARANTA_SUPERADMIN_FULL_NAME", default="Env Superadmin")
GARANTA_SUPERADMIN_ENABLED = env.bool("GARANTA_SUPERADMIN_ENABLED", default=False)
DIDIT_ENVIRONMENT = env("DIDIT_ENVIRONMENT", default=ENVIRONMENT)
DIDIT_SESSION_PROVIDER = env("DIDIT_SESSION_PROVIDER", default="mock")
DIDIT_API_BASE_URL = env("DIDIT_API_BASE_URL", default="https://verification.didit.me")
DIDIT_API_KEY = env("DIDIT_API_KEY", default="")
DIDIT_API_TIMEOUT_SECONDS = env.int("DIDIT_API_TIMEOUT_SECONDS", default=10)
DIDIT_WORKFLOW_ID = env("DIDIT_WORKFLOW_ID", default="didit-natural-person-lender-v1")
DIDIT_MOCK_VERIFICATION_BASE_URL = env(
    "DIDIT_MOCK_VERIFICATION_BASE_URL",
    default="https://mock.didit.local/verify",
)
DIDIT_CALLBACK_URL = env("DIDIT_CALLBACK_URL", default="")
DIDIT_CALLBACK_METHOD = env("DIDIT_CALLBACK_METHOD", default="both")
DIDIT_LANGUAGE = env("DIDIT_LANGUAGE", default="en")
DIDIT_WEBHOOK_SECRET = env("DIDIT_WEBHOOK_SECRET", default="")
DIDIT_WEBHOOK_REQUIRE_SIGNATURE = env.bool(
    "DIDIT_WEBHOOK_REQUIRE_SIGNATURE",
    default=ENVIRONMENT != "local",
)
COMMUNICATIONS_EMAIL_PROVIDER = env("COMMUNICATIONS_EMAIL_PROVIDER", default="mock")
COMMUNICATIONS_DISPATCH_LIMIT = env.int("COMMUNICATIONS_DISPATCH_LIMIT", default=50)
COMMUNICATIONS_IMMEDIATE_AUTH_EMAILS = env.bool(
    "COMMUNICATIONS_IMMEDIATE_AUTH_EMAILS",
    default=True,
)
# Anonymous public-site writes (COMMS-DEC-009): fixed cache windows, as the auth limits.
# Form limits count accepted submissions; newsletter limits count every request, except
# the global confirmation-email cap, which counts confirmation emails queued.
PUBLIC_ENQUIRY_IP_10_MINUTE_LIMIT = env.int("PUBLIC_ENQUIRY_IP_10_MINUTE_LIMIT", default=3)
PUBLIC_ENQUIRY_IP_DAILY_LIMIT = env.int("PUBLIC_ENQUIRY_IP_DAILY_LIMIT", default=10)
PUBLIC_ENQUIRY_EMAIL_DAILY_LIMIT = env.int("PUBLIC_ENQUIRY_EMAIL_DAILY_LIMIT", default=3)
PUBLIC_ENQUIRY_GLOBAL_DAILY_LIMIT = env.int("PUBLIC_ENQUIRY_GLOBAL_DAILY_LIMIT", default=200)
NEWSLETTER_SUBSCRIBE_IP_HOURLY_LIMIT = env.int("NEWSLETTER_SUBSCRIBE_IP_HOURLY_LIMIT", default=5)
NEWSLETTER_SUBSCRIBE_IP_DAILY_LIMIT = env.int("NEWSLETTER_SUBSCRIBE_IP_DAILY_LIMIT", default=20)
NEWSLETTER_CONFIRMATION_GLOBAL_DAILY_LIMIT = env.int(
    "NEWSLETTER_CONFIRMATION_GLOBAL_DAILY_LIMIT",
    default=500,
)
NEWSLETTER_TOKEN_IP_HOURLY_LIMIT = env.int("NEWSLETTER_TOKEN_IP_HOURLY_LIMIT", default=30)
SCHEDULED_JOBS_ACTOR_EMAIL = env("SCHEDULED_JOBS_ACTOR_EMAIL", default="")
SCHEDULED_JOBS_EMAIL_MAX_AGE_MINUTES = env.int("SCHEDULED_JOBS_EMAIL_MAX_AGE_MINUTES", default=5)
# Pre-deployment review P-5: jobs that run every few minutes (assisted-recovery links).
SCHEDULED_JOBS_FREQUENT_MAX_AGE_MINUTES = env.int(
    "SCHEDULED_JOBS_FREQUENT_MAX_AGE_MINUTES", default=15
)
SCHEDULED_JOBS_DAILY_MAX_AGE_MINUTES = env.int("SCHEDULED_JOBS_DAILY_MAX_AGE_MINUTES", default=1800)
SCHEDULED_JOBS_RUNNING_TIMEOUT_MINUTES = env.int(
    "SCHEDULED_JOBS_RUNNING_TIMEOUT_MINUTES",
    default=120,
)
QA_DEV_MODE_ALLOWED = env.bool("QA_DEV_MODE_ALLOWED", default=False)
# 18.10: new investments need a declaration, no necessary open compliance review and no overdue
# re-verification. Always on; only the test suite switches it off for tests of other features.
COMPLIANCE_DECLARATIONS_REQUIRED = True
# 18.10 (Q13): publication needs every kept security verified with its documents. Always on; only
# the test suite switches it off for tests of other features.
SECURITY_PROOFS_REQUIRED = True
# Maintenance CLI only. Never enable this on the serving application process.
QA_DATA_RESET_ALLOWED = env.bool("QA_DATA_RESET_ALLOWED", default=False)
QA_DEV_MODE_SNAPSHOT_DIR = env(
    "QA_DEV_MODE_SNAPSHOT_DIR",
    default=str(BASE_DIR / "tmp" / "qa-dev-snapshots"),
)
QA_DEV_MODE_MAX_ADVANCE_DAYS = env.int("QA_DEV_MODE_MAX_ADVANCE_DAYS", default=120)
SENDGRID_API_KEY = env("SENDGRID_API_KEY", default="")
SENDGRID_FROM_EMAIL = env("SENDGRID_FROM_EMAIL", default="notifications@banxum.com")
SENDGRID_FROM_NAME = env("SENDGRID_FROM_NAME", default=PLATFORM_BRAND_NAME)
SENDGRID_TIMEOUT_SECONDS = env.int("SENDGRID_TIMEOUT_SECONDS", default=10)
TWILIO_EMAIL_API_KEY_SID = env("TWILIO_EMAIL_API_KEY_SID", default="")
TWILIO_EMAIL_API_KEY_SECRET = env("TWILIO_EMAIL_API_KEY_SECRET", default="")
TWILIO_EMAIL_FROM_EMAIL = env(
    "TWILIO_EMAIL_FROM_EMAIL",
    default="notifications@nxnarena.com",
)
TWILIO_EMAIL_FROM_NAME = env("TWILIO_EMAIL_FROM_NAME", default=PLATFORM_BRAND_NAME)
TWILIO_EMAIL_TIMEOUT_SECONDS = env.int("TWILIO_EMAIL_TIMEOUT_SECONDS", default=10)
FX_RATE_PROVIDER = env(
    "FX_RATE_PROVIDER",
    default="mock" if ENVIRONMENT == "local" else "yahoo_finance",
)
FX_YAHOO_CHART_URL = env(
    "FX_YAHOO_CHART_URL",
    default="https://query1.finance.yahoo.com/v8/finance/chart",
)
FX_YAHOO_TIMEOUT_SECONDS = env.int("FX_YAHOO_TIMEOUT_SECONDS", default=10)
FX_YAHOO_USER_AGENT = env(
    "FX_YAHOO_USER_AGENT",
    default="BANXUM/1.0 provider-check",
)
REDIS_URL = env("REDIS_URL", default="redis://localhost:6379/0")
CACHE_URL = env(
    "CACHE_URL",
    default=REDIS_URL if ENVIRONMENT in {"staging", "production"} else "",
)
if CACHE_URL:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": CACHE_URL,
        }
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "banxum-local-cache",
        }
    }

DEFAULT_RENDERER_CLASSES = ["rest_framework.renderers.JSONRenderer"]
if ENVIRONMENT == "local":
    DEFAULT_RENDERER_CLASSES.append("rest_framework.renderers.BrowsableAPIRenderer")

REST_FRAMEWORK = {
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    # 18.12 (ASVS V4.1): deny by default; public views say AllowAny explicitly.
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_RENDERER_CLASSES": DEFAULT_RENDERER_CLASSES,
}

SPECTACULAR_SETTINGS = {
    "TITLE": "BANXUM API",
    "DESCRIPTION": "Internal API for BANXUM investor and admin portals.",
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "ENUM_NAME_OVERRIDES": {
        "AdminTaskPriorityEnum": "backend.apps.admin_ops.models.AdminTaskPriority.choices",
        "SignInMethodEnum": "backend.apps.accounts_auth.models.SignInMethod.choices",
        "SignInResultEnum": "backend.apps.accounts_auth.models.SignInResult.choices",
        "AdminTaskStatusEnum": "backend.apps.admin_ops.models.AdminTaskStatus.choices",
        "AdminTaskTypeEnum": "backend.apps.admin_ops.models.AdminTaskType.choices",
        "BorrowerDocumentTypeEnum": ("backend.apps.entities.models.BorrowerDocumentType.choices"),
        "BorrowerEntityTypeEnum": "backend.apps.entities.models.BorrowerEntityType.choices",
        "BorrowerKybStatusEnum": "backend.apps.entities.models.BorrowerKybStatus.choices",
        # 18.9: Swiss creditor modes ("sandbox", "ten_twenty") in every serializer.
        "SwissCreditorModeEnum": ["sandbox", "ten_twenty"],
        "KycStatusEnum": "backend.apps.kyc_compliance.models.KycStatus.choices",
        # 18.10: keep the KYC manual-review name; the compliance review decision gets its own.
        "DecisionEnum": "backend.apps.kyc_compliance.models.KycManualReviewDecisionType.choices",
        "ComplianceReviewDecisionEnum": ["close", "more_information"],
        "RepaymentTypeEnum": "backend.apps.loans.models.RepaymentType.choices",
        "RiskRatingEnum": "backend.apps.loans.models.RiskRating.choices",
        "PurposeEnum": "backend.apps.loans.models.LoanPurpose.choices",
        "SmartInvestCurrencyEnum": "backend.apps.smart_invest.models.SmartInvestCurrency.choices",
        "BalanceReturnFailureStatusEnum": (
            "backend.apps.ledger.models.BalanceReturnFailureStatus.choices"
        ),
        "BalanceReturnFailureReasonEnum": (
            "backend.apps.ledger.models.BalanceReturnFailureReason.choices"
        ),
        # 18.3: new choice fields reuse these value sets; keep the existing names stable.
        "CategoryEnum": "backend.apps.documents.models.DocumentCategory.choices",
        "AdminUserDocumentArtifactRequestOutputFormatEnum": [("pdf", "pdf"), ("csv", "csv")],
        "SmartInvestRepaymentEnum": (
            "backend.apps.smart_invest.models.SmartInvestRepaymentOption.choices"
        ),
        "SmartInvestCollateralEnum": "backend.apps.smart_invest.api.serializers.COLLATERAL_CHOICES",
        "PublicEnquiryProposalEnum": (
            "backend.apps.communications.api.serializers.PROPOSAL_CHOICES"
        ),
        "PublicEnquiryTopicEnum": "backend.apps.communications.api.serializers.TOPIC_CHOICES",
        "PublicEnquiryCompanyKindEnum": ["company"],
        "PublicEnquiryOriginatorKindEnum": ["originator"],
        "PublicEnquiryContactKindEnum": ["contact"],
        "NewsletterSourceEnum": "backend.apps.communications.models.NewsletterSource.choices",
        "LoanRecoveryStageStatusEnum": (
            "backend.apps.servicing.models.LoanRecoveryStageStatus.choices"
        ),
    },
}

CELERY_BROKER_URL = REDIS_URL
CELERY_RESULT_BACKEND = REDIS_URL
