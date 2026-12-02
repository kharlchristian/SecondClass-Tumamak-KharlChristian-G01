import os

os.environ.setdefault("DJANGO_SECRET_KEY", "test-only-key-not-for-deployment")

from .settings import *  # noqa: F403


DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": os.getenv("DJANGO_TEST_DATABASE", ":memory:"),
    }
}

DEBUG = True
MIDDLEWARE = [
    middleware
    for middleware in MIDDLEWARE
    if middleware != "whitenoise.middleware.WhiteNoiseMiddleware"
]
