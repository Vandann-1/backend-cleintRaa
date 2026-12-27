from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403, F401
from .base import DATABASES, env

DEBUG = False

SECRET_KEY = env("SECRET_KEY")
if len(SECRET_KEY) < 32 or SECRET_KEY.startswith("replace-with"):
    raise ImproperlyConfigured("Staging SECRET_KEY must be at least 32 characters.")

ALLOWED_HOSTS = env.list("ALLOWED_HOSTS")
if not ALLOWED_HOSTS or "*" in ALLOWED_HOSTS:
    raise ImproperlyConfigured("Staging ALLOWED_HOSTS must be explicitly configured.")

if env("DATABASE_URL", default=""):
    DATABASES = {"default": env.db("DATABASE_URL")}
if "sqlite" in DATABASES["default"]["ENGINE"]:
    raise ImproperlyConfigured("Staging must use PostgreSQL.")

CORS_ALLOW_ALL_ORIGINS = False
CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS")
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS")
SESSION_COOKIE_SECURE = env.bool("SESSION_COOKIE_SECURE", default=True)
CSRF_COOKIE_SECURE = env.bool("CSRF_COOKIE_SECURE", default=True)
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
