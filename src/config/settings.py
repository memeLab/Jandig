import os
import re
import tomllib
from datetime import timedelta
from socket import gethostbyname, gethostname

import environ
import sentry_sdk
from django.core.exceptions import ImproperlyConfigured
from django.utils.translation import gettext_lazy as _
from django_prose_editor.config import html_tags
from sentry_sdk.integrations.django import DjangoIntegration

ROOT_DIR = environ.Path(__file__) - 3  # three folders back (/jandig/src/config)
BASE_DIR = ROOT_DIR.path("src")


env = environ.Env()

READ_DOT_ENV_FILE = env.bool("DJANGO_READ_DOT_ENV_FILE", default=True)
if READ_DOT_ENV_FILE:
    # OS environment variables take precedence over variables from .env
    env.read_env(str(ROOT_DIR.path(".env")))

DEBUG = env.bool("DJANGO_DEBUG", False)

CSRF_TRUSTED_ORIGINS = ["https://*.jandig.app"]

AUTHENTICATION_BACKENDS = ["config.auth_backends.EmailOrUsernameModelBackend"]

SECRET_KEY = env("DJANGO_SECRET_KEY")

ALLOWED_HOSTS = [
    "localhost",
    "0.0.0.0",
    "127.0.0.1",
    gethostname(),
    gethostbyname(gethostname()),
]
CUSTOM_ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["*"])
ALLOWED_HOSTS += CUSTOM_ALLOWED_HOSTS


DJANGO_ADMIN_URL = env("DJANGO_ADMIN_URL", default="admin/")

with open(ROOT_DIR.path("pyproject.toml"), "rb") as f:
    data = tomllib.load(f)
    version = data["project"]["version"]
# Sentry configuration
ENABLE_SENTRY = env("ENABLE_SENTRY", default=False)
HEALTH_CHECK_URL = env("HEALTH_CHECK_URL", default="api/v1/status/")
SENTRY_TRACES_SAMPLE_RATE = env("SENTRY_TRACES_SAMPLE_RATE", default=0.1)
SENTRY_ENVIRONMENT = env("SENTRY_ENVIRONMENT", default="")
SENTRY_RELEASE = env("SENTRY_RELEASE", default=version)


def traces_sampler(sampling_context):
    if wsgi_environ := sampling_context.get("wsgi_environ"):
        url = wsgi_environ.get("PATH_INFO", "")
    elif asgi_scope := sampling_context.get("asgi_scope"):
        url = asgi_scope.get("path", "")
    else:
        return SENTRY_TRACES_SAMPLE_RATE

    is_health_check = url == f"/{HEALTH_CHECK_URL}"
    is_django_admin = re.search(f"^/{DJANGO_ADMIN_URL.strip('/')}/*", url) is not None
    if is_health_check or is_django_admin:
        return 0
    return SENTRY_TRACES_SAMPLE_RATE


if ENABLE_SENTRY:
    SENTRY_DSN = env("SENTRY_DSN")
    sentry_sdk.init(
        dsn=SENTRY_DSN,
        environment=SENTRY_ENVIRONMENT,
        integrations=[DjangoIntegration()],
        # If you wish to associate users to errors (assuming you are using
        # django.contrib.auth) you may enable sending PII data.
        send_default_pii=True,
        traces_sampler=traces_sampler,
        release=SENTRY_RELEASE,
    )

EXTERNAL_APPS = [
    "corsheaders",
    "django_extensions",
    "django_htmx",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.messages",
    "django.contrib.sessions",
    "django.contrib.staticfiles",
    "pghistory.admin",
    "pghistory",
    "pgtrigger",
    "rest_framework_simplejwt",
    "rest_framework.authtoken",
    "rest_framework",
    "django_prose_editor",
]

INTERNAL_APPS = [
    "blog",
    "core",
    "users",
]

INSTALLED_APPS = EXTERNAL_APPS + INTERNAL_APPS

DEBUG_TOOLBAR_CONFIG = {"SHOW_TOOLBAR_CALLBACK": "config.settings.debug"}
TOOLBAR_ENABLED = env.bool("DEBUG_TOOLBAR", False)


DJANGO_PROSE_EDITOR_EXTENSIONS = [
    {
        "js": ["/static/js/prose_image.js"],
        "extensions": {
            "AddImage": html_tags(
                tags=["img"],
                attributes={"img": ["src", "alt", "title", "width", "height"]},
            )
        },
    },
]


def debug(_):
    return TOOLBAR_ENABLED


MIDDLEWARE = []

if TOOLBAR_ENABLED:
    INSTALLED_APPS += ["debug_toolbar"]
    MIDDLEWARE += ["debug_toolbar.middleware.DebugToolbarMiddleware"]

MIDDLEWARE += [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django_htmx.middleware.HtmxMiddleware",
]

ROOT_URLCONF = "config.urls"

PAGE_SIZE = 20
MODAL_PAGE_SIZE = 40
OBJECT_MODAL_PAGE_SIZE = 16

REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
        "rest_framework.renderers.BrowsableAPIRenderer",
    ],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.LimitOffsetPagination",
    "PAGE_SIZE": PAGE_SIZE,
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
}
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=5),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=1),
    "TOKEN_OBTAIN_SERIALIZER": "users.serializers.JandigJWTSerializer",
}
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.jinja2.Jinja2",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "environment": "config.jinja2.environment",
        },
    },
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

USE_POSTGRES = env.bool("USE_POSTGRES", default=True)
if USE_POSTGRES:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "HOST": env("POSTGRES_HOST", default="localhost"),
            "NAME": env("POSTGRES_DB", default="jandig"),
            "USER": env("POSTGRES_USER", default="jandig"),
            "PASSWORD": env("POSTGRES_PASSWORD"),
            "OPTIONS": {
                "pool": True,
            },
        },
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": os.path.join(ROOT_DIR, "db.sqlite3"),
        }
    }


AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOCALE_PATHS = (os.path.join(str(ROOT_DIR), "locale"),)

LANGUAGE_CODE = "en"

LANGUAGES = (
    ("en", _("English")),
    ("pt-br", _("Brazilian Portuguese")),
    ("es", _("European Spanish")),
)

TIME_ZONE = "UTC"

USE_I18N = True

USE_TZ = True

# LOGIN / LOGOUT
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "home"
LOGOUT_REDIRECT_URL = "home"


DEFAULT_FROM_EMAIL = env("SMTP_SENDER_MAIL", default="jandig@memelab.com.br")
# Django 6.1 replaced the EMAIL_* settings with MAILERS; defining both is an
# error, so don't add EMAIL_HOST, EMAIL_PORT, etc. back.
MAILERS = {
    "default": {
        "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
        "OPTIONS": {
            "host": env("SMTP_SERVER", default="mailpit"),
            "port": env.int("SMTP_PORT", default=1025),
            "username": env("SMTP_USER", default="jandig@jandig.com"),
            "password": env("SMTP_PASSWORD", default=""),
            "use_tls": env.bool("SMTP_USE_TLS", default=False),
        },
    },
}

# Turnstile
TURNSTILE_ENABLED = env("TURNSTILE_ENABLED", default=False)
TURNSTILE_SITE_KEY = env("TURNSTILE_SITE_KEY", default="")
TURNSTILE_SECRET_KEY = env("TURNSTILE_SECRET_KEY", default="")

# Upload size limits, in bytes (#1010). Checked in core.upload_limits before
# an upload is read or parsed.
MAX_SVG_MARKER_UPLOAD_SIZE = env.int(
    "MAX_SVG_MARKER_UPLOAD_SIZE", default=1 * 1024 * 1024
)
MAX_RASTER_MARKER_UPLOAD_SIZE = env.int(
    "MAX_RASTER_MARKER_UPLOAD_SIZE", default=20 * 1024 * 1024
)
MAX_IMAGE_OBJECT_UPLOAD_SIZE = env.int(
    "MAX_IMAGE_OBJECT_UPLOAD_SIZE", default=2 * 1024 * 1024
)
MAX_VIDEO_OBJECT_UPLOAD_SIZE = env.int(
    "MAX_VIDEO_OBJECT_UPLOAD_SIZE", default=30 * 1024 * 1024
)
MAX_GLB_OBJECT_UPLOAD_SIZE = env.int(
    "MAX_GLB_OBJECT_UPLOAD_SIZE", default=30 * 1024 * 1024
)
MAX_AUDIO_UPLOAD_SIZE = env.int("MAX_AUDIO_UPLOAD_SIZE", default=15 * 1024 * 1024)
# Thumbnails are rendered by the browser from a 600x600 canvas when a GLB is
# uploaded, so a genuine one is well under these limits.
MAX_THUMBNAIL_UPLOAD_SIZE = env.int(
    "MAX_THUMBNAIL_UPLOAD_SIZE", default=2 * 1024 * 1024
)
MAX_THUMBNAIL_DIMENSION = env.int("MAX_THUMBNAIL_DIMENSION", default=2048)
# Ceiling for a whole request body, enforced in config.asgi before Django
# reads it. It must fit the largest form: an object upload can carry a video
# or GLB, its thumbnail and an audio description (30 + 2 + 15 MB). 0 disables
# it, e.g. when the reverse proxy already enforces one.
MAX_REQUEST_BODY_SIZE = env.int("MAX_REQUEST_BODY_SIZE", default=50 * 1024 * 1024)

###########################
#### Storage settings  ####
###########################
AWS_S3_OBJECT_PARAMETERS = {
    "CacheControl": "max-age=86400",
}
AWS_ACCESS_KEY_ID = os.getenv("AWS_ACCESS_KEY_ID", "")
AWS_SECRET_ACCESS_KEY = os.getenv("AWS_SECRET_ACCESS_KEY", "")
AWS_STORAGE_BUCKET_NAME = os.getenv("AWS_STORAGE_BUCKET_NAME", "")
AWS_S3_REGION_NAME = os.getenv("AWS_S3_REGION_NAME", "us-east-2")
AWS_DEFAULT_ACL = os.getenv("AWS_DEFAULT_ACL", None)
AWS_STATIC_LOCATION = os.getenv("AWS_STATIC_LOCATION", "static")
AWS_MEDIA_LOCATION = os.getenv("AWS_MEDIA_LOCATION", "media")

# Where static and media files live:
#   local -> on disk, served by Django under /static and /media (uv run jandig)
#   rustfs -> RustFS bucket at localhost:9000 (docker compose)
#   s3     -> AWS S3 behind the CDN (production)
STORAGE_BACKEND = env("STORAGE_BACKEND", default="s3").lower()
if STORAGE_BACKEND not in ("local", "rustfs", "s3"):
    raise ImproperlyConfigured(
        f"STORAGE_BACKEND must be local, rustfs or s3, got {STORAGE_BACKEND!r}"
    )

if STORAGE_BACKEND == "local":
    STATIC_URL = "/static/"
    MEDIA_URL = "/media/"
    STATIC_ROOT = os.path.join(ROOT_DIR, "static")
    MEDIA_ROOT = os.path.join(ROOT_DIR, "media")
elif STORAGE_BACKEND == "rustfs":
    AWS_S3_ENDPOINT_URL = os.getenv("RUSTFS_S3_ENDPOINT_URL", "http://storage:9000")
    AWS_S3_CUSTOM_DOMAIN = f"localhost:9000/{AWS_STORAGE_BUCKET_NAME}"
    AWS_S3_USE_SSL = False
    AWS_S3_SECURE_URLS = False
    AWS_S3_URL_PROTOCOL = "http:"
else:
    AWS_S3_CUSTOM_DOMAIN = os.getenv("AWS_STATIC_URL", "cdn.jandig.app")
    AWS_S3_URL_PROTOCOL = "https:"

# Static configuration
# Add your own apps statics in this list
BASE_SRC_PATH = "/jandig/src"
STATICFILES_DIRS = [
    os.path.join(BASE_SRC_PATH, "core", "static"),
    os.path.join(BASE_SRC_PATH, "users", "static"),
    os.path.join(BASE_SRC_PATH, "blog", "static"),
]

STATICFILES_FINDERS = [
    "django.contrib.staticfiles.finders.AppDirectoriesFinder",
]

AWS_PUBLIC_MEDIA_LOCATION = "media/public"

if STORAGE_BACKEND != "local":
    STORAGES = {
        "default": {
            "BACKEND": "config.storage_backends.PublicMediaStorage",
        },
        "staticfiles": {
            "BACKEND": "config.storage_backends.ManifestStaticStorage",
        },
    }
