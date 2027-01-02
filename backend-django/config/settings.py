import os
import re
import ipaddress
from pathlib import Path
import dj_database_url
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

def env(name, default=""):
    return os.environ.get("MOTION_AI_" + name, default)

def flag(name, default=False):
    value = env(name, str(default).lower()).lower()
    if value not in ("true", "false"):
        raise ImproperlyConfigured(f"MOTION_AI_{name} must be true or false")
    return value == "true"

DEBUG = flag("DEBUG")
TESTING = flag("TESTING")
SECRET_KEY = env("DJANGO_SECRET", "local-tests-only-not-a-production-secret" if TESTING else "")
JWT_SECRET = env("JWT_SECRET", "local-jwt-tests-only-separate-secret-12345" if TESTING else "")
if len(SECRET_KEY) < 32 or len(JWT_SECRET) < 32 or SECRET_KEY == JWT_SECRET:
    raise ImproperlyConfigured("Set separate MOTION_AI_DJANGO_SECRET and MOTION_AI_JWT_SECRET (32+ random characters)")
BEHIND_ALB = flag("BEHIND_ALB")
PROXY_MODE = env("PROXY_MODE", "alb" if BEHIND_ALB else "none").lower()
if PROXY_MODE not in ("none", "alb", "render", "caddy"):
    raise ImproperlyConfigured("MOTION_AI_PROXY_MODE must be none, alb, render or caddy")
try:
    TRUSTED_PROXY_NETWORKS = tuple(ipaddress.ip_network(v.strip(), strict=True) for v in env("TRUSTED_PROXY_CIDRS", "127.0.0.1/32,::1/128,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,fc00::/7").split(",") if v.strip())
    if not TRUSTED_PROXY_NETWORKS or any(v.prefixlen == 0 for v in TRUSTED_PROXY_NETWORKS):
        raise ValueError()
except ValueError:
    raise ImproperlyConfigured("Set explicit trusted proxy CIDRs; /0 is not allowed") from None
EDGE_RATE_LIMIT_ENABLED = flag("EDGE_RATE_LIMIT_ENABLED", not TESTING)
EDGE_REQUEST_RATE = int(env("EDGE_REQUEST_RATE", "600"))
EDGE_AUTH_RATE = int(env("EDGE_AUTH_RATE", "60"))
EDGE_CALLBACK_RATE = int(env("EDGE_CALLBACK_RATE", "600"))
if any(not 1 <= value <= 100000 for value in (EDGE_REQUEST_RATE, EDGE_AUTH_RATE, EDGE_CALLBACK_RATE)):
    raise ImproperlyConfigured("Edge request limits must be between 1 and 100000 per minute")
ALLOWED_HOSTS = [x.strip() for x in env("ALLOWED_HOSTS", "localhost,127.0.0.1,testserver" if TESTING else "").split(",") if x.strip()]
render_hostname = ""
if PROXY_MODE == "render":
    render_hostname = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "").strip().lower()
    if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.onrender\.com", render_hostname):
        raise ImproperlyConfigured("Render must supply an exact RENDER_EXTERNAL_HOSTNAME")
    if render_hostname not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append(render_hostname)
if not ALLOWED_HOSTS or "*" in ALLOWED_HOSTS:
    raise ImproperlyConfigured("Set explicit MOTION_AI_ALLOWED_HOSTS")
INSTALLED_APPS = ["django.contrib.auth", "django.contrib.contenttypes", "django.contrib.sessions", "rest_framework", "studio"]
MIDDLEWARE = ["django.middleware.security.SecurityMiddleware", "django.contrib.sessions.middleware.SessionMiddleware", "django.middleware.common.CommonMiddleware", "django.middleware.csrf.CsrfViewMiddleware", "django.contrib.auth.middleware.AuthenticationMiddleware", "django.middleware.clickjacking.XFrameOptionsMiddleware", "studio.middleware.ApiHeaders", "studio.localization.WebLocaleMiddleware"]
MIDDLEWARE.insert(0, "studio.request_security.RequestSecurityMiddleware")
MIDDLEWARE.insert(MIDDLEWARE.index("django.contrib.auth.middleware.AuthenticationMiddleware")+1, "studio.request_security.OwnerRequestMiddleware")
ROOT_URLCONF = "config.urls"
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True, "OPTIONS": {"context_processors": ["django.template.context_processors.request", "django.contrib.auth.context_processors.auth"]}}]
OWNER_USERNAME = env("OWNER_USERNAME")
try:
    OWNER_ALLOWED_NETWORKS = tuple(ipaddress.ip_network(v.strip(), strict=True) for v in env("OWNER_ALLOWED_CIDRS").split(",") if v.strip())
    if any(v.prefixlen == 0 for v in OWNER_ALLOWED_NETWORKS):
        raise ValueError()
except ValueError:
    raise ImproperlyConfigured("Set explicit owner IP CIDRs; /0 is not allowed") from None
SESSION_COOKIE_NAME = "motion_owner_session"
SESSION_COOKIE_PATH = "/owner/"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Strict"
SESSION_COOKIE_AGE = 3600
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
FAL_ONLY = flag("FAL_ONLY", True)
FAL_BILLING_KEY = env("FAL_BILLING_KEY")
from decimal import Decimal, InvalidOperation
try:
    USD_INR_RATE = Decimal(env("USD_INR_RATE", "0"))
    if not USD_INR_RATE.is_finite() or not 0 <= USD_INR_RATE <= 10000 or USD_INR_RATE != USD_INR_RATE.quantize(Decimal('0.000001')):
        raise ValueError()
except (InvalidOperation, ValueError):
    raise ImproperlyConfigured("MOTION_AI_USD_INR_RATE must be between 0 and 10000 with at most six decimal places") from None
WSGI_APPLICATION = "config.wsgi.application"
DATABASES = {"default": dj_database_url.parse(env("DATABASE_URL", "sqlite:///" + str(BASE_DIR / "test.sqlite3") if TESTING else ""), conn_max_age=0, conn_health_checks=True)}
if not TESTING and DATABASES["default"]["ENGINE"] != "django.db.backends.postgresql":
    raise ImproperlyConfigured("Production requires PostgreSQL; SQLite is only for tests")
if DATABASES["default"]["ENGINE"] == "django.db.backends.postgresql":
    DATABASES["default"]["DISABLE_SERVER_SIDE_CURSORS"] = True
    DATABASES["default"].setdefault("OPTIONS", {}).update({"connect_timeout": 5, "options": "-c statement_timeout=10000 -c lock_timeout=3000"})
REDIS_URL = env("REDIS_URL")
if not TESTING and not REDIS_URL:
    raise ImproperlyConfigured("Set shared MOTION_AI_REDIS_URL for multi-instance rate limiting")
CACHES = {"default": {"BACKEND": "django_redis.cache.RedisCache", "LOCATION": REDIS_URL, "OPTIONS": {"CLIENT_CLASS": "django_redis.client.DefaultClient", "SOCKET_CONNECT_TIMEOUT": 2, "SOCKET_TIMEOUT": 2}}} if REDIS_URL else {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
REST_FRAMEWORK = {"DEFAULT_AUTHENTICATION_CLASSES": ["studio.authentication.MotionAuthentication"], "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"], "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"], "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"], "EXCEPTION_HANDLER": "studio.errors.exception_handler", "UNAUTHENTICATED_USER": None}
AUTH_PASSWORD_VALIDATORS = [{"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"}, {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"}]
USE_TZ = True
TIME_ZONE = "UTC"
FCM_PROJECT_ID = env("FCM_PROJECT_ID")
FCM_CREDENTIALS_FILE = env("FCM_CREDENTIALS_FILE")
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
APPEND_SLASH = False
DATA_UPLOAD_MAX_MEMORY_SIZE = 32 * 1024
SECURE_SSL_REDIRECT = flag("SSL_REDIRECT", not TESTING)
SECURE_HSTS_SECONDS = 31536000 if not TESTING else 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_CONTENT_TYPE_NOSNIFF = True
CSRF_COOKIE_SECURE = not TESTING
SESSION_COOKIE_SECURE = not TESTING
# Enable only behind the selected trusted platform proxy. AWS ingress must be restricted to its ALB.
if PROXY_MODE in ("alb", "render", "caddy"):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
CSRF_TRUSTED_ORIGINS = [x.strip() for x in env("CSRF_TRUSTED_ORIGINS").split(",") if x.strip()]
if render_hostname and "https://" + render_hostname not in CSRF_TRUSTED_ORIGINS:
    CSRF_TRUSTED_ORIGINS.append("https://" + render_hostname)
GOOGLE_CLIENT_ID = env("GOOGLE_CLIENT_ID")
AUTH_ENABLED = flag("AUTH_ENABLED")
SESSION_SECONDS = int(env("SESSION_SECONDS", "86400"))
REFRESH_DAYS = int(env("REFRESH_DAYS", "90"))
WEB_ENABLED = flag("WEB_ENABLED", True)
# Retired: old server WEB_TRIAL_MODE/WEB_WELCOME_CREDITS values cannot reactivate
# trial ceilings or change the shared Google-account welcome grant.
WEB_TRIAL_MODE = False
WEB_TEST_GATE_ENABLED = flag("WEB_TEST_GATE_ENABLED", False)
WEB_TEST_USERNAME = env("WEB_TEST_USERNAME", "")
WEB_TEST_PASSWORD = env("WEB_TEST_PASSWORD", "")
WEB_VISITOR_TRACKING_ENABLED = flag("WEB_VISITOR_TRACKING_ENABLED", True)
if WEB_TEST_GATE_ENABLED and (not WEB_TEST_USERNAME or ":" in WEB_TEST_USERNAME or len(WEB_TEST_PASSWORD) < 16):
    raise ImproperlyConfigured("Set MOTION_AI_WEB_TEST_USERNAME and a 16+ character MOTION_AI_WEB_TEST_PASSWORD")
WEB_PUBLIC_URL = env("WEB_PUBLIC_URL").rstrip("/")
if WEB_PUBLIC_URL:
    from urllib.parse import urlsplit
    web_origin = urlsplit(WEB_PUBLIC_URL)
    if web_origin.scheme != "https" or not web_origin.hostname or web_origin.username or web_origin.password or web_origin.path or web_origin.query or web_origin.fragment:
        raise ImproperlyConfigured("MOTION_AI_WEB_PUBLIC_URL must be an HTTPS origin without a path")
    if web_origin.hostname not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append(web_origin.hostname)
    if WEB_PUBLIC_URL not in CSRF_TRUSTED_ORIGINS:
        CSRF_TRUSTED_ORIGINS.append(WEB_PUBLIC_URL)
WEB_SESSION_COOKIE = "motion_web_session"
RAZORPAY_ENABLED = flag("RAZORPAY_ENABLED")
RAZORPAY_MODE = env("RAZORPAY_MODE", "test")
RAZORPAY_KEY_ID = env("RAZORPAY_KEY_ID")
RAZORPAY_KEY_SECRET = env("RAZORPAY_KEY_SECRET")
RAZORPAY_WEBHOOK_SECRET = env("RAZORPAY_WEBHOOK_SECRET")
RAZORPAY_ALLOW_LIVE = flag("RAZORPAY_ALLOW_LIVE")
WEB_PACK_PRICES = {credits: int(env(f"WEB_PACK_{credits}_PRICE_PAISE", "0")) for credits in (2500, 5000, 10000, 20000)}
WEB_PACK_PRICES.update({80: int(env("WEB_PACK_80_PRICE_PAISE", "4900")), 200: int(env("WEB_PACK_200_PRICE_PAISE", "9900"))})
ENABLE_MINI_PACKS = flag("ENABLE_MINI_PACKS", True)
TRUST_EDGE_COUNTRY = flag("TRUST_EDGE_COUNTRY")
WEB_USD_PACK_PRICES = {n: int(env(f"WEB_PACK_{n}_PRICE_USD_CENTS", "0")) for n in (80, 200, 2500, 5000, 10000, 20000)}
if any(v < 0 or v > 100_000_000 for v in WEB_USD_PACK_PRICES.values()):
    raise ImproperlyConfigured("Invalid USD credit-pack display price")
if RAZORPAY_MODE not in ("test", "live") or any(v < 0 or v > 100_000_000 for v in WEB_PACK_PRICES.values()):
    raise ImproperlyConfigured("Invalid MotionMagic web payment configuration")
if any(c in RAZORPAY_KEY_ID + RAZORPAY_KEY_SECRET + RAZORPAY_WEBHOOK_SECRET for c in "\r\n\x00"):
    raise ImproperlyConfigured("Invalid Razorpay credentials")
if RAZORPAY_ENABLED and (not RAZORPAY_KEY_ID or not RAZORPAY_KEY_SECRET or not RAZORPAY_WEBHOOK_SECRET or (RAZORPAY_MODE == "live" and not RAZORPAY_ALLOW_LIVE)):
    raise ImproperlyConfigured("Razorpay needs key ID, key secret, webhook secret and explicit live-payment enablement")
AWS_REGION = env("AWS_REGION", "ap-south-1")
S3_BUCKET = env("S3_BUCKET")
AWS_ACCESS_KEY_ID = env("AWS_ACCESS_KEY_ID")
AWS_SECRET_ACCESS_KEY = env("AWS_SECRET_ACCESS_KEY")
AWS_SESSION_TOKEN = env("AWS_SESSION_TOKEN")
MEDIACONVERT_ENABLED = flag("MEDIACONVERT_ENABLED")
VIDEO_STUDIO_ENABLED = flag("VIDEO_STUDIO_ENABLED")
VIDEO_STUDIO_TEST_PLAN = env("VIDEO_STUDIO_TEST_PLAN", "").strip().lower()
VIDEO_STUDIO_TRIAL_ENABLED = flag("VIDEO_STUDIO_TRIAL_ENABLED")
VIDEO_STUDIO_WEB_PREVIEW_ENABLED = flag("VIDEO_STUDIO_WEB_PREVIEW_ENABLED")
PIXABAY_API_KEY = env("PIXABAY_API_KEY").strip()
VIDEO_STUDIO_EXPORTS_ENABLED = flag("VIDEO_STUDIO_EXPORTS_ENABLED")
VIDEO_STUDIO_TEMPLATE_COST = max(0, int(env("VIDEO_STUDIO_TEMPLATE_COST_CENTS", "0")))
VIDEO_STUDIO_AVATAR_COST = max(0, int(env("VIDEO_STUDIO_AVATAR_COST_CENTS", "0")))
VIDEO_STUDIO_SONG_COST = max(0, int(env("VIDEO_STUDIO_SONG_COST_CENTS", "0")))
ELEVENLABS_API_KEY = env("ELEVENLABS_API_KEY")
ELEVENLABS_VOICE_ID = env("ELEVENLABS_VOICE_ID")
VIDEO_STUDIO_TESTER_EMAILS = frozenset(
    email.strip().casefold() for email in env("VIDEO_STUDIO_TESTER_EMAILS").split(",") if email.strip()
)
MEDIACONVERT_ROLE_ARN = env("MEDIACONVERT_ROLE_ARN").strip()
if MEDIACONVERT_ENABLED and (not S3_BUCKET or not re.fullmatch(
        r"arn:aws:iam::[0-9]{12}:role/[A-Za-z0-9+=,.@_/-]+", MEDIACONVERT_ROLE_ARN)):
    raise ImproperlyConfigured("MediaConvert needs an S3 bucket and a valid IAM service role ARN")
MAX_UPLOAD_BYTES = int(env("MAX_UPLOAD_BYTES", str(2 * 1024**3)))
GATEWAY_URL = env("GATEWAY_URL").rstrip("/")
GATEWAY_TOKEN = env("GATEWAY_TOKEN")
GEMINI_API_KEY = env("GEMINI_API_KEY")
FAL_KEY = env("FAL_KEY")
FAL_OVERHEAD_PAISE = int(env("FAL_OVERHEAD_PAISE", "0"))
LONG_STORY_SECOND_COST = int(env("LONG_STORY_COST_PAISE_PER_SECOND", "0"))
LONG_STORY_PLAN_COST = int(env("LONG_STORY_PLAN_COST_PAISE", "0"))
OPENAI_API_KEY = env("OPENAI_API_KEY")
OPENAI_STORY_MODEL = env("OPENAI_STORY_MODEL", "gpt-5.6-terra")
from studio.fal_catalog import variants as fal_variants
FAL_RATE_COSTS = {slug: int(env(cost_env, "0")) for slug, _, _, cost_env in fal_variants()}
GEMINI_BASE_URL = env("GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1").rstrip("/")
GEMINI_INTERACTIONS_URL = env("GEMINI_INTERACTIONS_URL", "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
GEMINI_MAX_INPUT_BYTES = int(env("GEMINI_MAX_INPUT_BYTES", str(10 * 1024**2)))
GEMINI_MAX_OUTPUT_BYTES = int(env("GEMINI_MAX_OUTPUT_BYTES", str(32 * 1024**2)))
GEMINI_MAX_VIDEO_BYTES = int(env("GEMINI_MAX_VIDEO_BYTES", str(512 * 1024**2)))
GEMINI_OVERHEAD_PAISE = int(env("GEMINI_OVERHEAD_PAISE", "0"))
GEMINI_RATE_COSTS = {
    ("gemini-nano-banana-2.1", size): int(env(f"GEMINI_NANO_21_{size}_COST_PAISE", "0"))
    for size in ("1K", "2K", "4K")
} | {
    ("gemini-3.1-flash-image", size): int(env(f"GEMINI_NANO_2_{size}_COST_PAISE", "0"))
    for size in ("1K", "2K", "4K")
} | {
    ("gemini-3.1-flash-lite-image", "1K"): int(env("GEMINI_LITE_1K_COST_PAISE", "0")),
} | {
    ("gemini-3-pro-image", size): int(env(f"GEMINI_PRO_{size}_COST_PAISE", "0"))
    for size in ("1K", "2K", "4K")
}
GEMINI_VIDEO_RATE_COSTS = {
    resolution: int(env(f"GEMINI_OMNI_{resolution.upper()}_COST_PAISE_PER_SECOND", "0"))
    for resolution in ("720p", "1080p", "4k")
}
# 200 customer credits have a $1 face value. fal cost settings are USD cents.
# A 16,667 bps markup plus an assumed 15% Play fee targets a 25% contribution
# margin after that fee, before tax, hosting, storage, refunds and FX movement.
CREDIT_ONLY_MODE = env("CREDIT_ONLY_MODE", "true").lower() == "true"
MARKUP_BPS = 16_667 if CREDIT_ONLY_MODE else int(env("MARKUP_BPS", "90000"))
STORE_FEE_BPS = 1_500 if CREDIT_ONLY_MODE else int(env("STORE_FEE_BPS", "0"))
DAILY_PROVIDER_BUDGET_PAISE = int(env("DAILY_PROVIDER_BUDGET_PAISE", "0"))
WELCOME_CREDITS = int(env("WELCOME_CREDITS", "300"))
# Use one shard for a small launch budget. At AWS scale use up to 64, together
# with a budget large enough for the most expensive single generation per shard.
BUDGET_SHARDS = int(env("BUDGET_SHARDS", "64"))
MAX_ACTIVE_JOBS = int(env("MAX_ACTIVE_JOBS", "3"))
GENERATION_LEASE_SECONDS = int(env("GENERATION_LEASE_SECONDS", "1200"))
PLAY_ENABLED = flag("PLAY_ENABLED")
ENABLE_CREDIT_PACKS = flag("ENABLE_CREDIT_PACKS")  # Retired 500-credit flag; retained for environment compatibility.
ENABLE_TOPUPS = flag("ENABLE_TOPUPS")  # Retired 500-credit flag; packs now use their individual switches.
ENABLE_PACK_2500 = flag("ENABLE_PACK_2500")
ENABLE_PACK_5000 = flag("ENABLE_PACK_5000")
ENABLE_PACK_10000 = flag("ENABLE_PACK_10000")
ENABLE_PACK_20000 = flag("ENABLE_PACK_20000")
VIDEO_STUDIO_PLAY_MONTHLY = flag("VIDEO_STUDIO_PLAY_MONTHLY")
SUBSCRIPTIONS_ENABLED = flag("SUBSCRIPTIONS_ENABLED") and not CREDIT_ONLY_MODE
CURRENT_SITE_URL = env("CURRENT_SITE_URL").rstrip("/")
if CURRENT_SITE_URL and not CURRENT_SITE_URL.startswith("https://"):
    raise ImproperlyConfigured("MOTION_AI_CURRENT_SITE_URL must be HTTPS")
# An explicit audience remains available for an advanced proxy configuration;
# normally it is derived from the one canonical public site URL.
PLAY_PUBSUB_AUDIENCE = env("PLAY_PUBSUB_AUDIENCE") or (CURRENT_SITE_URL + "/api/v1/billing/play-notifications" if CURRENT_SITE_URL else "")
PLAY_PUBSUB_SERVICE_ACCOUNT = env("PLAY_PUBSUB_SERVICE_ACCOUNT")
PLAY_PACKAGE = env("PLAY_PACKAGE", "com.gamixtv.MotionMagicAI")
PLAY_CREDENTIALS_FILE = env("PLAY_CREDENTIALS_FILE")
BILLING_ENCRYPTION_KEY = env("BILLING_ENCRYPTION_KEY")
if not (0 <= STORE_FEE_BPS < 10000 and 0 <= MARKUP_BPS <= 100000):
    raise ImproperlyConfigured("Invalid markup or fee basis points")
if not 0 <= WELCOME_CREDITS <= 10000:
    raise ImproperlyConfigured("Welcome credits must be between 0 and 10,000")
if not 1 <= BUDGET_SHARDS <= 64:
    raise ImproperlyConfigured("Budget shards must be between 1 and 64")
if not (300 <= SESSION_SECONDS <= 2592000):
    raise ImproperlyConfigured("Session duration must be 5 minutes to 30 days")
if not 1 <= REFRESH_DAYS <= 90:
    raise ImproperlyConfigured("MOTION_AI_REFRESH_DAYS must be between 1 and 90")
if not 120 <= GENERATION_LEASE_SECONDS <= 3600:
    raise ImproperlyConfigured("Generation lease must be 120 to 3600 seconds")
if AUTH_ENABLED and not GOOGLE_CLIENT_ID.endswith(".apps.googleusercontent.com"):
    raise ImproperlyConfigured("Configure a Google Web OAuth client ID")
if PLAY_ENABLED and (not PLAY_CREDENTIALS_FILE or not BILLING_ENCRYPTION_KEY):
    raise ImproperlyConfigured("Play Billing requires service credentials and an encryption key")
if GATEWAY_URL and (not GATEWAY_URL.startswith("https://") or not GATEWAY_TOKEN or not S3_BUCKET):
    raise ImproperlyConfigured("The generation gateway requires HTTPS, a server token and an S3 bucket")
if not FAL_ONLY and GEMINI_API_KEY and (not GEMINI_BASE_URL.startswith("https://") or not GEMINI_INTERACTIONS_URL.startswith("https://") or not S3_BUCKET):
    raise ImproperlyConfigured("Gemini image generation requires HTTPS and an S3 bucket")
if bool(AWS_ACCESS_KEY_ID) != bool(AWS_SECRET_ACCESS_KEY):
    raise ImproperlyConfigured("Set both MOTION_AI_AWS_ACCESS_KEY_ID and MOTION_AI_AWS_SECRET_ACCESS_KEY")
if not 1024 <= GEMINI_MAX_INPUT_BYTES <= 20 * 1024**2 or not 1024 <= GEMINI_MAX_OUTPUT_BYTES <= 64 * 1024**2:
    raise ImproperlyConfigured("Invalid Gemini input/output byte limit")
if not 1024**2 <= GEMINI_MAX_VIDEO_BYTES <= MAX_UPLOAD_BYTES:
    raise ImproperlyConfigured("Invalid Gemini video byte limit")
if GEMINI_OVERHEAD_PAISE < 0 or any(value < 0 for value in (*GEMINI_RATE_COSTS.values(), *GEMINI_VIDEO_RATE_COSTS.values())):
    raise ImproperlyConfigured("Gemini costs must be non-negative integer paise")
if FAL_OVERHEAD_PAISE < 0 or min(LONG_STORY_SECOND_COST, LONG_STORY_PLAN_COST) < 0 or any(value < 0 for value in FAL_RATE_COSTS.values()):
    raise ImproperlyConfigured("fal costs must be non-negative integer paise")
