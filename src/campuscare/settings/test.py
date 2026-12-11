"""Settings for pytest. Uses SQLite in memory unless TEST_DATABASE_URL is set (CI uses PostgreSQL)."""

from .base import *  # noqa: F403
from .base import env

DEBUG = False
SECRET_KEY = "test-only-secret-key"  # noqa: S105  # nosec B105
DATABASES = {"default": env.db("TEST_DATABASE_URL", default="sqlite:///:memory:")}
DATABASES["default"]["ATOMIC_REQUESTS"] = True
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]  # fast in tests only
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
REST_FRAMEWORK = {
    **REST_FRAMEWORK,  # noqa: F405
    "DEFAULT_THROTTLE_RATES": {
        "user": "10000/min",
        "anon": "10000/min",
        "login": "10000/min",
        "register": "10000/min",
    },
}

# Uploaded test files go to a throwaway folder, never the real media folder.
import tempfile  # noqa: E402

MEDIA_ROOT = Path(tempfile.gettempdir()) / "campuscare-test-media"  # noqa: F405
