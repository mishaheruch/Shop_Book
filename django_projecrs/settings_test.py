from .settings import *  # noqa: F401,F403
from .settings import MIDDLEWARE

DEBUG = False

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
    }
}

MIDDLEWARE = [m for m in MIDDLEWARE if not m.startswith("silk.")]

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
DEFAULT_FROM_EMAIL = "shop@example.com"

STRIPE_SECRET_KEY = "sk_test_dummy"
STRIPE_PUBLISHABLE_KEY = "pk_test_dummy"
STRIPE_WEBHOOK_SECRET = "whsec_test_dummy"
STRIPE_CURRENCY = "uah"

LANGUAGE_CODE = "uk"

LOGGING = {"version": 1, "disable_existing_loggers": False}
