import importlib
import sys

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.urls import reverse
from rest_framework.test import APIClient


@pytest.mark.django_db
def test_workspace_health_and_docs():
    client = APIClient()
    response = client.get(reverse("health-check"), HTTP_X_REQUEST_ID="req-ws-001")

    assert response.status_code == 200
    data = response.json()
    assert data["service"] == "workspace-service"
    assert data["status"] == "healthy"
    assert data["database"] == "connected"
    assert response["X-Request-ID"] == "req-ws-001"

    assert client.get(reverse("schema")).status_code == 200
    assert client.get(reverse("swagger-ui")).status_code == 200


def test_production_settings_reject_wildcard_hosts(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "a-very-strong-production-secret-key-at-least-32-chars")
    monkeypatch.setenv("ALLOWED_HOSTS", "*")
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "https://app.clientera.io")
    monkeypatch.setenv("CSRF_TRUSTED_ORIGINS", "https://app.clientera.io")
    sys.modules.pop("config.settings.production", None)

    with pytest.raises(ImproperlyConfigured, match="ALLOWED_HOSTS"):
        importlib.import_module("config.settings.production")
