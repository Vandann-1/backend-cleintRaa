import re

import pytest
from django.core import mail

from apps.accounts.models import Session


def _extract_token_from_mail() -> str:
    assert len(mail.outbox) > 0
    match = re.search(r"token=([A-Za-z0-9_-]+)", mail.outbox[-1].body)
    assert match is not None
    return match.group(1)


@pytest.mark.django_db
def test_register_verify_login_refresh_and_logout_flow(api_client):
    # Register
    reg_resp = api_client.post(
        "/api/v1/auth/register/",
        {
            "name": "Asha Rao",
            "email": "asha@example.com",
            "password": "VeryStrongPassword!123",
        },
        format="json",
    )
    assert reg_resp.status_code == 201
    reg_data = reg_resp.json()
    assert reg_data["email"] == "asha@example.com"
    assert reg_data["name"] == "Asha Rao"
    assert reg_data["is_verified"] is False

    # Verify email
    verify_token = _extract_token_from_mail()
    verify_resp = api_client.post(
        "/api/v1/auth/verify-email/",
        {"token": verify_token},
        format="json",
    )
    assert verify_resp.status_code == 200
    assert verify_resp.json()["is_verified"] is True

    # Resend verification always returns 200 (anti-enumeration)
    resend_resp = api_client.post(
        "/api/v1/auth/resend-verification/",
        {"email": "nonexistent@example.com"},
        format="json",
    )
    assert resend_resp.status_code == 200

    # Login
    login_resp = api_client.post(
        "/api/v1/auth/login/",
        {"email": "asha@example.com", "password": "VeryStrongPassword!123"},
        format="json",
        HTTP_USER_AGENT="Mozilla/5.0 TestBrowser",
    )
    assert login_resp.status_code == 200
    tokens = login_resp.json()
    assert "access" in tokens and "refresh" in tokens

    # Refresh rotates token and updates session
    refresh_resp = api_client.post(
        "/api/v1/auth/refresh/",
        {"refresh": tokens["refresh"]},
        format="json",
    )
    assert refresh_resp.status_code == 200
    new_tokens = refresh_resp.json()
    assert new_tokens["refresh"] != tokens["refresh"]

    # Old refresh token is blacklisted
    reuse_resp = api_client.post(
        "/api/v1/auth/refresh/",
        {"refresh": tokens["refresh"]},
        format="json",
    )
    assert reuse_resp.status_code == 401

    # Logout revokes session and blacklists refresh token
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {new_tokens['access']}")
    logout_resp = api_client.post(
        "/api/v1/auth/logout/",
        {"refresh": new_tokens["refresh"]},
        format="json",
    )
    assert logout_resp.status_code == 200

    # Access token tied to revoked session is now rejected
    me_after_logout = api_client.get("/api/v1/me/")
    assert me_after_logout.status_code == 401


@pytest.mark.django_db
def test_forgot_and_reset_password_revokes_sessions(api_client, make_user):
    user = make_user(email="reset@example.com", password="OldPassword!123")

    # Forgot password gives identical 200 reply for known and unknown emails
    resp_unknown = api_client.post(
        "/api/v1/auth/forgot-password/",
        {"email": "missing@example.com"},
        format="json",
    )
    resp_known = api_client.post(
        "/api/v1/auth/forgot-password/",
        {"email": "reset@example.com"},
        format="json",
    )
    assert resp_unknown.status_code == 200
    assert resp_known.status_code == 200
    assert resp_unknown.json() == resp_known.json()

    # Log in to create an active session
    login_resp = api_client.post(
        "/api/v1/auth/login/",
        {"email": "reset@example.com", "password": "OldPassword!123"},
        format="json",
    )
    access_token = login_resp.json()["access"]

    reset_token = _extract_token_from_mail()
    reset_resp = api_client.post(
        "/api/v1/auth/reset-password/",
        {"token": reset_token, "new_password": "NewStrongPassword!456"},
        format="json",
    )
    assert reset_resp.status_code == 200
    assert Session.objects.filter(user=user, revoked_at__isnull=True).count() == 0

    # Old access token rejected
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access_token}")
    assert api_client.get("/api/v1/me/").status_code == 401

    # Can log in with new password
    api_client.credentials()
    new_login = api_client.post(
        "/api/v1/auth/login/",
        {"email": "reset@example.com", "password": "NewStrongPassword!456"},
        format="json",
    )
    assert new_login.status_code == 200


@pytest.mark.django_db
def test_change_password_and_me_endpoints(auth_client):
    client, user, _ = auth_client()

    # GET /me/
    get_resp = client.get("/api/v1/me/")
    assert get_resp.status_code == 200
    assert get_resp.json()["email"] == user.email

    # PATCH /me/
    patch_resp = client.patch("/api/v1/me/", {"name": "Updated Name"}, format="json")
    assert patch_resp.status_code == 200
    assert patch_resp.json()["name"] == "Updated Name"

    # Change password
    cp_resp = client.post(
        "/api/v1/auth/change-password/",
        {
            "current_password": "StrongPass!123",
            "new_password": "BrandNewPassword!999",
        },
        format="json",
    )
    assert cp_resp.status_code == 200

    # Old session revoked; log back in and delete own account
    login_resp = client.post(
        "/api/v1/auth/login/",
        {"email": user.email, "password": "BrandNewPassword!999"},
        format="json",
    )
    assert login_resp.status_code == 200
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {login_resp.json()['access']}")

    del_resp = client.delete("/api/v1/me/")
    assert del_resp.status_code == 204
    user.refresh_from_db()
    assert user.is_active is False
    assert user.deleted_at is not None


@pytest.mark.django_db
def test_sessions_list_and_revoke_device_and_isolation(api_client, make_user):
    user1 = make_user(email="u1@example.com", password="StrongPass!123")
    user2 = make_user(email="u2@example.com", password="StrongPass!123")

    # Two logins for user1
    login1 = api_client.post(
        "/api/v1/auth/login/",
        {"email": user1.email, "password": "StrongPass!123", "device": "Laptop"},
        format="json",
    ).json()
    login2 = api_client.post(
        "/api/v1/auth/login/",
        {"email": user1.email, "password": "StrongPass!123", "device": "Phone"},
        format="json",
    ).json()

    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {login1['access']}")
    list_resp = api_client.get("/api/v1/me/sessions/")
    assert list_resp.status_code == 200
    sessions = list_resp.json()["results"]
    assert len(sessions) == 2

    phone_session = next(s for s in sessions if s["device"] == "Phone")
    del_resp = api_client.delete(f"/api/v1/me/sessions/{phone_session['id']}/")
    assert del_resp.status_code == 204

    # Phone refresh and access tokens no longer work
    refresh_phone_resp = api_client.post(
        "/api/v1/auth/refresh/",
        {"refresh": login2["refresh"]},
        format="json",
    )
    assert refresh_phone_resp.status_code == 401
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {login2['access']}")
    assert api_client.get("/api/v1/me/").status_code == 401

    # User2 cannot revoke user1's session (404)
    login_u2 = api_client.post(
        "/api/v1/auth/login/",
        {"email": user2.email, "password": "StrongPass!123", "device": "U2"},
        format="json",
    ).json()
    laptop_session = next(s for s in sessions if s["device"] == "Laptop")
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {login_u2['access']}")
    assert api_client.delete(f"/api/v1/me/sessions/{laptop_session['id']}/").status_code == 404
