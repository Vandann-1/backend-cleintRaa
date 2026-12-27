import importlib
import sys

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.urls import reverse
from rest_framework.test import APIClient


@pytest.mark.django_db
def test_authorization_health_and_docs():
    client = APIClient()
    response = client.get(reverse("health-check"), HTTP_X_REQUEST_ID="req-authz-001")

    assert response.status_code == 200
    data = response.json()
    assert data["service"] == "authorization-service"
    assert data["status"] == "healthy"
    assert data["database"] == "connected"
    assert response["X-Request-ID"] == "req-authz-001"

    assert client.get(reverse("schema")).status_code == 200
    assert client.get(reverse("swagger-ui")).status_code == 200


def test_staging_settings_reject_sqlite(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "a-very-strong-staging-secret-key-at-least-32-chars")
    monkeypatch.setenv("ALLOWED_HOSTS", "authz-staging.clientera.io")
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "https://staging.clientera.io")
    monkeypatch.setenv("CSRF_TRUSTED_ORIGINS", "https://staging.clientera.io")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///tmp.db")
    sys.modules.pop("config.settings.staging", None)

    with pytest.raises(ImproperlyConfigured, match="PostgreSQL"):
        importlib.import_module("config.settings.staging")
