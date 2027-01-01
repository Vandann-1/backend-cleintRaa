from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower

from apps.core.models import TimeStampedUUIDModel, WorkspaceScopedModel


class Permission(TimeStampedUUIDModel):
    """Canonical RBAC permission code following resource.action naming."""

    code = models.CharField(max_length=100, unique=True)
    description = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        db_table = "access_permission"
        ordering = ["code"]

    def __str__(self) -> str:
        return self.code


class Role(WorkspaceScopedModel):
    """Workspace-scoped system or custom role."""

    name = models.CharField(max_length=80)
    is_system = models.BooleanField(default=False)
    rank = models.PositiveSmallIntegerField(default=10)

    class Meta:
        db_table = "access_role"
        ordering = ["-rank", "name"]
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                "workspace",
                condition=Q(deleted_at__isnull=True),
                name="uniq_access_role_workspace_name_ci",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.workspace_id})"


class RolePermission(TimeStampedUUIDModel):
    """Mapping between a workspace role and its granted permissions."""

    role = models.ForeignKey(
        Role,
        on_delete=models.CASCADE,
        related_name="role_permissions",
    )
    permission = models.ForeignKey(
        Permission,
        on_delete=models.CASCADE,
        related_name="role_permissions",
    )

    class Meta:
        db_table = "access_role_permission"
        constraints = [
            models.UniqueConstraint(
                fields=["role", "permission"],
                name="uniq_access_role_permission",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.role_id}:{self.permission_id}"
