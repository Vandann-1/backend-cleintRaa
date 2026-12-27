import re

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

User = get_user_model()


def _extract_token(email_body: str) -> str:
    match = re.search(r"token=([A-Za-z0-9_-]+)", email_body)
    assert match is not None, f"No token found in email body: {email_body}"
    return match.group(1)


@pytest.mark.django_db
def test_register_creates_user_sends_verification_and_returns_jwt(mailoutbox):
    client = APIClient()
    response = client.post(
        reverse("auth-register"),
        {
            "email": "  NewFounder@ClientEra.IO ",
            "full_name": "New Founder",
            "password": "V!ctor#9821!Sky",
            "job_title": "CEO",
        },
        format="json",
    )

    assert response.status_code == 201
    data = response.json()
    assert data["user"]["email"] == "newfounder@clientera.io"
    assert data["user"]["is_email_verified"] is False
    assert "password" not in data["user"]
    assert "access" in data["tokens"]
    assert "refresh" in data["tokens"]
    assert len(mailoutbox) == 1
    assert mailoutbox[0].to == ["newfounder@clientera.io"]


@pytest.mark.django_db
def test_register_rejects_duplicate_case_insensitive_email_and_weak_password():
    client = APIClient()
    User.objects.create_user(
        email="taken@clientera.io",
        password="V!ctor#9821!Sky",
        full_name="Taken",
    )

    dup_resp = client.post(
        reverse("auth-register"),
        {
            "email": "TAKEN@clientera.io",
            "full_name": "Duplicate",
            "password": "V!ctor#9821!Sky",
        },
        format="json",
    )
    assert dup_resp.status_code == 400
    assert dup_resp.json()["success"] is False

    weak_resp = client.post(
        reverse("auth-register"),
        {
            "email": "weak@clientera.io",
            "full_name": "Weak",
            "password": "password123",
        },
        format="json",
    )
    assert weak_resp.status_code == 400
    assert "password" in weak_resp.json()["error"]["details"]


@pytest.mark.django_db
def test_login_refresh_rotation_and_logout_blacklist():
    client = APIClient()
    reg_resp = client.post(
        reverse("auth-register"),
        {
            "email": "auth@clientera.io",
            "full_name": "Auth User",
            "password": "V!ctor#9821!Sky",
        },
        format="json",
    )
    assert reg_resp.status_code == 201

    bad_login = client.post(
        reverse("auth-login"),
        {"email": "auth@clientera.io", "password": "WrongPassword!999"},
        format="json",
    )
    assert bad_login.status_code == 401

    login_resp = client.post(
        reverse("auth-login"),
        {"email": "AUTH@clientera.io", "password": "V!ctor#9821!Sky"},
        format="json",
    )
    assert login_resp.status_code == 200
    tokens = login_resp.json()["tokens"]

    refresh_resp = client.post(
        reverse("auth-token-refresh"),
        {"refresh": tokens["refresh"]},
        format="json",
    )
    assert refresh_resp.status_code == 200
    rotated = refresh_resp.json()
    assert rotated["refresh"] != tokens["refresh"]

    # Reusing rotated refresh token must fail
    reused_resp = client.post(
        reverse("auth-token-refresh"),
        {"refresh": tokens["refresh"]},
        format="json",
    )
    assert reused_resp.status_code == 401

    client.credentials(HTTP_AUTHORIZATION=f"Bearer {rotated['access']}")
    logout_resp = client.post(
        reverse("auth-logout"),
        {"refresh": rotated["refresh"]},
        format="json",
    )
    assert logout_resp.status_code == 200

    after_logout = client.post(
        reverse("auth-token-refresh"),
        {"refresh": rotated["refresh"]},
        format="json",
    )
    assert after_logout.status_code == 401


@pytest.mark.django_db
def test_email_verification_and_resend_flow(mailoutbox):
    client = APIClient()
    client.post(
        reverse("auth-register"),
        {
            "email": "verify@clientera.io",
            "full_name": "Verify User",
            "password": "V!ctor#9821!Sky",
        },
        format="json",
    )
    token_1 = _extract_token(mailoutbox[-1].body)

    resend_resp = client.post(
        reverse("auth-resend-verification"),
        {"email": "verify@clientera.io"},
        format="json",
    )
    assert resend_resp.status_code == 200
    token_2 = _extract_token(mailoutbox[-1].body)
    assert token_2 != token_1

    # Prior token was invalidated when resend issued a new token
    stale_resp = client.post(
        reverse("auth-verify-email"),
        {"token": token_1},
        format="json",
    )
    assert stale_resp.status_code == 400

    verify_resp = client.post(
        reverse("auth-verify-email"),
        {"token": token_2},
        format="json",
    )
    assert verify_resp.status_code == 200
    assert verify_resp.json()["is_email_verified"] is True

    # Single-use token cannot be replayed
    replay_resp = client.post(
        reverse("auth-verify-email"),
        {"token": token_2},
        format="json",
    )
    assert replay_resp.status_code == 400

    # Non-existent email resend does not leak account existence
    unknown_resp = client.post(
        reverse("auth-resend-verification"),
        {"email": "nobody@clientera.io"},
        format="json",
    )
    assert unknown_resp.status_code == 200


@pytest.mark.django_db
def test_forgot_reset_and_change_password_revoke_sessions(mailoutbox):
    client = APIClient()
    reg_resp = client.post(
        reverse("auth-register"),
        {
            "email": "reset@clientera.io",
            "full_name": "Reset User",
            "password": "V!ctor#9821!Sky",
        },
        format="json",
    )
    old_refresh = reg_resp.json()["tokens"]["refresh"]

    forgot_resp = client.post(
        reverse("auth-forgot-password"),
        {"email": "reset@clientera.io"},
        format="json",
    )
    assert forgot_resp.status_code == 200
    reset_token = _extract_token(mailoutbox[-1].body)

    reset_resp = client.post(
        reverse("auth-reset-password"),
        {"token": reset_token, "new_password": "M@rble#7410!Rain"},
        format="json",
    )
    assert reset_resp.status_code == 200

    # Old refresh token was revoked on password reset
    assert (
        client.post(
            reverse("auth-token-refresh"),
            {"refresh": old_refresh},
            format="json",
        ).status_code
        == 401
    )

    # Old password fails, new password succeeds
    assert (
        client.post(
            reverse("auth-login"),
            {"email": "reset@clientera.io", "password": "V!ctor#9821!Sky"},
            format="json",
        ).status_code
        == 401
    )
    new_login = client.post(
        reverse("auth-login"),
        {"email": "reset@clientera.io", "password": "M@rble#7410!Rain"},
        format="json",
    )
    assert new_login.status_code == 200

    access = new_login.json()["tokens"]["access"]
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    change_resp = client.post(
        reverse("auth-change-password"),
        {
            "current_password": "M@rble#7410!Rain",
            "new_password": "C@nyon#5530!Wind",
        },
        format="json",
    )
    assert change_resp.status_code == 200


@pytest.mark.django_db
def test_profile_update_and_account_deactivation():
    client = APIClient()
    reg_resp = client.post(
        reverse("auth-register"),
        {
            "email": "profile@clientera.io",
            "full_name": "Before Name",
            "password": "V!ctor#9821!Sky",
        },
        format="json",
    )
    tokens = reg_resp.json()["tokens"]
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")

    patch_resp = client.patch(
        reverse("user-me"),
        {
            "full_name": "After Name",
            "phone": "+91-9876543210",
            "is_platform_admin": True,
            "is_email_verified": True,
        },
        format="json",
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["full_name"] == "After Name"
    assert patch_resp.json()["is_email_verified"] is False

    user = User.objects.get(email="profile@clientera.io")
    assert user.is_platform_admin is False

    deact_resp = client.post(
        reverse("user-deactivate"),
        {"password": "V!ctor#9821!Sky"},
        format="json",
    )
    assert deact_resp.status_code == 200

    user.refresh_from_db()
    assert user.is_active is False

    # Deactivated account cannot log in or refresh
    client.credentials()
    assert (
        client.post(
            reverse("auth-login"),
            {"email": "profile@clientera.io", "password": "V!ctor#9821!Sky"},
            format="json",
        ).status_code
        == 401
    )
    assert (
        client.post(
            reverse("auth-token-refresh"),
            {"refresh": tokens["refresh"]},
            format="json",
        ).status_code
        == 401
    )
