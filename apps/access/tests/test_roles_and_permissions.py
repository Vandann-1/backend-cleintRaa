import re

import pytest
from django.core import mail

from apps.access.models import Role
from apps.workspaces.models import Invitation


@pytest.mark.django_db
def test_roles_permissions_custom_role_and_isolation(auth_client, make_user):
    owner_client, owner_user, _ = auth_client(
        make_user(email="owner@example.com", name="Owner")
    )
    other_client, _, _ = auth_client(
        make_user(email="other@example.com", name="Other")
    )

    # Create workspace for owner & workspace for other user
    ws1 = owner_client.post("/api/v1/workspaces/", {"name": "Alpha Co"}, format="json").json()
    ws2 = other_client.post("/api/v1/workspaces/", {"name": "Beta Co"}, format="json").json()

    # Permissions list
    perms_resp = owner_client.get("/api/v1/permissions/")
    assert perms_resp.status_code == 200
    assert perms_resp.json()["count"] > 10

    # My permissions in ws1
    my_perms_resp = owner_client.get(
        "/api/v1/me/permissions/",
        HTTP_X_WORKSPACE_ID=ws1["id"],
    )
    assert my_perms_resp.status_code == 200
    assert my_perms_resp.json()["role"]["name"] == "Owner"
    assert "workspace.delete" in my_perms_resp.json()["permissions"]

    # List roles in ws1
    roles_resp = owner_client.get("/api/v1/roles/", HTTP_X_WORKSPACE_ID=ws1["id"])
    assert roles_resp.status_code == 200
    assert roles_resp.json()["count"] == 4

    # Create custom role
    custom_resp = owner_client.post(
        "/api/v1/roles/",
        {"name": "Billing Clerk", "permissions": ["invoice.view", "invoice.create"]},
        format="json",
        HTTP_X_WORKSPACE_ID=ws1["id"],
    )
    assert custom_resp.status_code == 201
    custom_role = custom_resp.json()
    assert set(custom_role["permissions"]) == {"invoice.view", "invoice.create"}

    # Rename custom role
    rename_resp = owner_client.patch(
        f"/api/v1/roles/{custom_role['id']}/",
        {"name": "Finance Clerk"},
        format="json",
        HTTP_X_WORKSPACE_ID=ws1["id"],
    )
    assert rename_resp.status_code == 200
    assert rename_resp.json()["name"] == "Finance Clerk"

    # Replace permissions on custom role
    put_resp = owner_client.put(
        f"/api/v1/roles/{custom_role['id']}/permissions/",
        {"permissions": ["invoice.view", "invoice.send"]},
        format="json",
        HTTP_X_WORKSPACE_ID=ws1["id"],
    )
    assert put_resp.status_code == 200
    assert set(put_resp.json()["permissions"]) == {"invoice.view", "invoice.send"}

    # System roles cannot be deleted or renamed
    member_role = Role.objects.get(workspace_id=ws1["id"], name="Member")
    assert (
        owner_client.delete(
            f"/api/v1/roles/{member_role.id}/",
            HTTP_X_WORKSPACE_ID=ws1["id"],
        ).status_code
        == 403
    )

    # Cross-workspace role access returns 404
    ws2_role = Role.objects.get(workspace_id=ws2["id"], name="Member")
    assert (
        owner_client.get(
            f"/api/v1/roles/{ws2_role.id}/",
            HTTP_X_WORKSPACE_ID=ws1["id"],
        ).status_code
        == 404
    )

    # Other user cannot access ws1 with X-Workspace-ID
    assert (
        other_client.get("/api/v1/roles/", HTTP_X_WORKSPACE_ID=ws1["id"]).status_code == 403
    )

    # Delete custom role succeeds when unused
    assert (
        owner_client.delete(
            f"/api/v1/roles/{custom_role['id']}/",
            HTTP_X_WORKSPACE_ID=ws1["id"],
        ).status_code
        == 204
    )


@pytest.mark.django_db
def test_cannot_delete_role_with_active_member_and_no_privilege_escalation(auth_client, make_user):
    owner_client, _, _ = auth_client(make_user(email="o@example.com"))
    admin_client, admin_user, _ = auth_client(make_user(email="a@example.com"))
    ws = owner_client.post("/api/v1/workspaces/", {"name": "Gamma Co"}, format="json").json()

    admin_role = Role.objects.get(workspace_id=ws["id"], name="Admin")
    custom_role = owner_client.post(
        "/api/v1/roles/",
        {"name": "Analyst", "permissions": ["client.view"]},
        format="json",
        HTTP_X_WORKSPACE_ID=ws["id"],
    ).json()

    # Invite admin_user with Admin role
    inv_resp = owner_client.post(
        "/api/v1/invitations/",
        {"email": admin_user.email, "role_id": str(admin_role.id)},
        format="json",
        HTTP_X_WORKSPACE_ID=ws["id"],
    )
    assert inv_resp.status_code == 201
    token = re.search(r"token=([A-Za-z0-9_-]+)", mail.outbox[-1].body).group(1)
    accept_admin = admin_client.post(
        "/api/v1/invitations/accept/",
        {"token": token},
        format="json",
    )
    assert accept_admin.status_code == 200

    # Admin cannot grant workspace.delete (which Admin doesn't have) to custom role
    esc_resp = admin_client.put(
        f"/api/v1/roles/{custom_role['id']}/permissions/",
        {"permissions": ["workspace.delete"]},
        format="json",
        HTTP_X_WORKSPACE_ID=ws["id"],
    )
    assert esc_resp.status_code == 403

    # Assign Analyst role to a 3rd user, then verify deleting Analyst returns 409
    third_client, third_user, _ = auth_client(make_user(email="t@example.com"))
    inv2 = owner_client.post(
        "/api/v1/invitations/",
        {"email": third_user.email, "role_id": custom_role["id"]},
        format="json",
        HTTP_X_WORKSPACE_ID=ws["id"],
    )
    assert inv2.status_code == 201
    token2 = re.search(r"token=([A-Za-z0-9_-]+)", mail.outbox[-1].body).group(1)
    accept_third = third_client.post(
        "/api/v1/invitations/accept/",
        {"token": token2},
        format="json",
    )
    assert accept_third.status_code == 200

    del_assigned = owner_client.delete(
        f"/api/v1/roles/{custom_role['id']}/",
        HTTP_X_WORKSPACE_ID=ws["id"],
    )
    assert del_assigned.status_code == 409
    assert Invitation.objects.filter(workspace_id=ws["id"]).count() == 2
