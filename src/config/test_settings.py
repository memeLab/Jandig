import environ

from config.settings import *
from config.settings import INSTALLED_APPS as BASE_INSTALLED_APPS
from config.settings import MIDDLEWARE as BASE_MIDDLEWARE

env = environ.Env()

# Keep real password checks in tests without production hashing costs.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

TOOLBAR_ENABLED = False
INSTALLED_APPS = [app for app in BASE_INSTALLED_APPS if app != "debug_toolbar"]
MIDDLEWARE = [
    middleware
    for middleware in BASE_MIDDLEWARE
    if middleware != "debug_toolbar.middleware.DebugToolbarMiddleware"
]

STORAGES = {
    "default": {
        "BACKEND": "inmemorystorage.InMemoryStorage",
    },
    "staticfiles": {
        "BACKEND": "inmemorystorage.InMemoryStorage",
    },
}


# Set MEDIA_URL to include the test server URL
MEDIA_URL = "http://testserver"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
    }
}

ROOT_DIR = env("ROOT_DIR", default="/jandig/")
