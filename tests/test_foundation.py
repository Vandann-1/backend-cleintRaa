import uuid

import pytest


@pytest.mark.django_db
def test_health_endpoint(api_client):
    response = api_client.get("/api/v1/health/")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}
    assert "X-Request-ID" in response.headers


@pytest.mark.django_db
def test_openapi_schema_and_swagger_ui(api_client):
    schema_resp = api_client.get("/api/v1/schema/")
    assert schema_resp.status_code == 200
    docs_resp = api_client.get("/api/v1/docs/")
    assert docs_resp.status_code == 200


@pytest.mark.django_db
def test_standard_validation_error_shape(api_client):
    response = api_client.post("/api/v1/auth/register/", {}, format="json")
    assert response.status_code == 400
    body = response.json()
    assert body["error"]["code"] == "validation_error"
    assert body["error"]["message"] == "Invalid input"
    assert "email" in body["error"]["fields"]
    assert "name" in body["error"]["fields"]
    assert "password" in body["error"]["fields"]


@pytest.mark.django_db
def test_standard_list_shape_and_pagination_limits(auth_client):
    client, _, _ = auth_client()
    for idx in range(3):
        resp = client.post(
            "/api/v1/workspaces/",
            {"name": f"Company {idx}"},
            format="json",
        )
        assert resp.status_code == 201

    list_resp = client.get("/api/v1/workspaces/?page=1&page_size=2")
    assert list_resp.status_code == 200
    payload = list_resp.json()
    assert set(payload.keys()) == {"count", "next", "previous", "results"}
    assert payload["count"] == 3
    assert len(payload["results"]) == 2
    assert payload["previous"] is None
    assert payload["next"] is not None
    uuid.UUID(payload["results"][0]["id"])
