import uuid

from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import BasePermission

from apps.core.errors import BadRequestError


def resolve_workspace_membership(request):
    """Resolve and verify active workspace membership from X-Workspace-ID."""
    if hasattr(request, "_cached_membership"):
        return request._cached_membership

    raw_workspace_id = request.headers.get("X-Workspace-ID", "").strip()
    if not raw_workspace_id:
        raise BadRequestError(
            detail="X-Workspace-ID header is required.",
            code="workspace_required",
        )

    try:
        workspace_uuid = uuid.UUID(raw_workspace_id)
    except ValueError as exc:
        raise BadRequestError(
            detail="X-Workspace-ID must be a valid UUID.",
            code="invalid_workspace_id",
        ) from exc

    from apps.workspaces.models import Membership

    membership = (
        Membership.objects.select_related("workspace", "role")
        .filter(
            user=request.user,
            workspace_id=workspace_uuid,
            status=Membership.Status.ACTIVE,
            deleted_at__isnull=True,
            workspace__deleted_at__isnull=True,
        )
        .first()
    )
    if membership is None:
        raise PermissionDenied(
            detail="You are not an active member of this workspace.",
            code="workspace_access_denied",
        )

    request._cached_membership = membership
    request.workspace = membership.workspace
    request.membership = membership
    request.workspace_role = membership.role
    return membership


class HasWorkspaceMembership(BasePermission):
    """Ensure the authenticated user is an active member of the X-Workspace-ID workspace."""

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        resolve_workspace_membership(request)
        return True


class HasWorkspacePermission(HasWorkspaceMembership):
    """Verify workspace membership and a view-defined RBAC permission code."""

    message = "You do not have permission to perform this action in this workspace."

    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False

        required = getattr(view, "required_permission", None)
        if required is None:
            permission_map = getattr(view, "permission_map", {})
            required = permission_map.get(request.method)

        if not required:
            return True

        from apps.access.services import role_has_permission

        if isinstance(required, (list, tuple, set)):
            return any(role_has_permission(request.membership.role, code) for code in required)
        return role_has_permission(request.membership.role, required)
