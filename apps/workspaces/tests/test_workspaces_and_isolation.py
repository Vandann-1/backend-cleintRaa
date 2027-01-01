import re

import pytest
from django.core import mail

from apps.access.models import Role
from apps.workspaces.models import Membership


def _last_mail_token() -> str:
    match = re.search(r"token=([A-Za-z0-9_-]+)", mail.outbox[-1].body)
    assert match is not None
    return match.group(1)


@pytest.mark.django_db
def test_workspace_crud_and_two_companies_isolation(auth_client, make_user):
    client1, _, _ = auth_client(make_user(email="c1@example.com", name="User One"))
    client2, _, _ = auth_client(make_user(email="c2@example.com", name="User Two"))

    # Create two separate companies
    ws1 = client1.post(
        "/api/v1/workspaces/",
        {"name": "Acme Corp", "currency": "USD", "timezone": "UTC"},
        format="json",
    ).json()
    ws2 = client2.post(
        "/api/v1/workspaces/",
        {"name": "Globex Inc", "currency": "EUR", "timezone": "Europe/Berlin"},
        format="json",
    ).json()

    # User1 sees only ws1; User2 sees only ws2
    assert [w["id"] for w in client1.get("/api/v1/workspaces/").json()["results"]] == [ws1["id"]]
    assert [w["id"] for w in client2.get("/api/v1/workspaces/").json()["results"]] == [ws2["id"]]

    # User1 gets 404 on /workspaces/{ws2_id}/
    assert client1.get(f"/api/v1/workspaces/{ws2['id']}/").status_code == 404

    # User1 gets 403 when passing ws2's ID in X-Workspace-ID
    assert (
        client1.get("/api/v1/members/", HTTP_X_WORKSPACE_ID=ws2["id"]).status_code == 403
    )

    # Missing X-Workspace-ID returns 400 standard error shape
    missing_hdr = client1.get("/api/v1/members/")
    assert missing_hdr.status_code == 400
    assert missing_hdr.json()["error"]["code"] == "workspace_required"

    # Cross-workspace member lookup returns 404
    ws2_member = Membership.objects.get(workspace_id=ws2["id"])
    assert (
        client1.get(
            f"/api/v1/members/{ws2_member.id}/",
            HTTP_X_WORKSPACE_ID=ws1["id"],
        ).status_code
        == 404
    )

    # Update workspace settings
    patch_resp = client1.patch(
        f"/api/v1/workspaces/{ws1['id']}/",
        {"name": "Acme Updated", "currency": "INR"},
        format="json",
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["currency"] == "INR"

    # Soft-delete workspace
    assert client1.delete(f"/api/v1/workspaces/{ws1['id']}/").status_code == 204
    assert client1.get(f"/api/v1/workspaces/{ws1['id']}/").status_code == 404


@pytest.mark.django_db
def test_invitations_members_hierarchy_and_last_owner_protection(auth_client, make_user):
    owner_client, owner_user, _ = auth_client(make_user(email="owner@co.com"))
    member_client, member_user, _ = auth_client(make_user(email="dev@co.com"))
    reject_client, reject_user, _ = auth_client(make_user(email="rej@co.com"))

    ws = owner_client.post("/api/v1/workspaces/", {"name": "Studio"}, format="json").json()
    owner_role = Role.objects.get(workspace_id=ws["id"], name="Owner")
    admin_role = Role.objects.get(workspace_id=ws["id"], name="Admin")
    member_role = Role.objects.get(workspace_id=ws["id"], name="Member")

    # Owner cannot be demoted when they are the last Owner (409)
    owner_membership = Membership.objects.get(workspace_id=ws["id"], user=owner_user)
    demote_last = owner_client.patch(
        f"/api/v1/members/{owner_membership.id}/",
        {"role_id": str(admin_role.id)},
        format="json",
        HTTP_X_WORKSPACE_ID=ws["id"],
    )
    assert demote_last.status_code == 409

    # Invite member_user as Admin
    inv_resp = owner_client.post(
        "/api/v1/invitations/",
        {"email": member_user.email, "role_id": str(admin_role.id)},
        format="json",
        HTTP_X_WORKSPACE_ID=ws["id"],
    )
    assert inv_resp.status_code == 201
    token = _last_mail_token()

    # Duplicate active invitation -> 409
    dup_resp = owner_client.post(
        "/api/v1/invitations/",
        {"email": member_user.email, "role_id": str(admin_role.id)},
        format="json",
        HTTP_X_WORKSPACE_ID=ws["id"],
    )
    assert dup_resp.status_code == 409

    # Another user cannot accept member_user's invitation (403)
    wrong_accept = reject_client.post(
        "/api/v1/invitations/accept/",
        {"token": token},
        format="json",
    )
    assert wrong_accept.status_code == 403

    # member_user accepts invitation
    acc_resp = member_client.post(
        "/api/v1/invitations/accept/",
        {"token": token},
        format="json",
    )
    assert acc_resp.status_code == 200
    admin_membership_id = acc_resp.json()["id"]

    # Admin cannot delete workspace (403)
    assert member_client.delete(f"/api/v1/workspaces/{ws['id']}/").status_code == 403

    # Admin cannot promote themselves or others to Owner (403)
    assert (
        member_client.patch(
            f"/api/v1/members/{admin_membership_id}/",
            {"role_id": str(owner_role.id)},
            format="json",
            HTTP_X_WORKSPACE_ID=ws["id"],
        ).status_code
        == 403
    )

    # Admin cannot remove Owner (403)
    assert (
        member_client.delete(
            f"/api/v1/members/{owner_membership.id}/",
            HTTP_X_WORKSPACE_ID=ws["id"],
        ).status_code
        == 403
    )

    # Owner invites reject_user and reject_user rejects
    inv2 = owner_client.post(
        "/api/v1/invitations/",
        {"email": reject_user.email, "role_id": str(member_role.id)},
        format="json",
        HTTP_X_WORKSPACE_ID=ws["id"],
    )
    assert inv2.status_code == 201
    token2 = _last_mail_token()
    reject_resp = reject_client.post(
        "/api/v1/invitations/reject/",
        {"token": token2},
        format="json",
    )
    assert reject_resp.status_code == 200

    # Owner invites another email and cancels it
    inv3 = owner_client.post(
        "/api/v1/invitations/",
        {"email": "cancel@co.com", "role_id": str(member_role.id)},
        format="json",
        HTTP_X_WORKSPACE_ID=ws["id"],
    )
    assert inv3.status_code == 201
    assert (
        owner_client.delete(
            f"/api/v1/invitations/{inv3.json()['id']}/",
            HTTP_X_WORKSPACE_ID=ws["id"],
        ).status_code
        == 204
    )

    # Owner removes admin member
    assert (
        owner_client.delete(
            f"/api/v1/members/{admin_membership_id}/",
            HTTP_X_WORKSPACE_ID=ws["id"],
        ).status_code
        == 204
    )
    assert (
        member_client.get("/api/v1/members/", HTTP_X_WORKSPACE_ID=ws["id"]).status_code == 403
    )
