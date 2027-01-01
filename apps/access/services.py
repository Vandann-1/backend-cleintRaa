from django.db import IntegrityError, transaction
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.core.errors import ConflictError

from .constants import (
    PERMISSION_DEFINITIONS,
    SYSTEM_ROLE_OWNER,
    SYSTEM_ROLE_PERMISSIONS,
    SYSTEM_ROLE_RANKS,
)
from .models import Permission, Role, RolePermission


def ensure_permissions_seeded() -> dict[str, Permission]:
    """Idempotently ensure all canonical permission codes exist in the database."""
    existing = {perm.code: perm for perm in Permission.objects.all()}
    missing = [
        Permission(code=code, description=desc)
        for code, desc in PERMISSION_DEFINITIONS
        if code not in existing
    ]
    if missing:
        Permission.objects.bulk_create(missing, ignore_conflicts=True)
        existing = {perm.code: perm for perm in Permission.objects.all()}
    return existing


@transaction.atomic
def provision_system_roles(*, workspace, created_by=None) -> dict[str, Role]:
    """Create the four system roles and their default permissions for a new workspace."""
    perm_map = ensure_permissions_seeded()
    roles: dict[str, Role] = {}

    for role_name, perm_codes in SYSTEM_ROLE_PERMISSIONS.items():
        role = Role.objects.create(
            workspace=workspace,
            created_by=created_by,
            name=role_name,
            is_system=True,
            rank=SYSTEM_ROLE_RANKS[role_name],
        )
        RolePermission.objects.bulk_create(
            [
                RolePermission(role=role, permission=perm_map[code])
                for code in perm_codes
                if code in perm_map
            ],
            ignore_conflicts=True,
        )
        roles[role_name] = role

    return roles


def role_has_permission(role: Role, permission_code: str) -> bool:
    """Check whether the given role grants the requested permission code."""
    return RolePermission.objects.filter(
        role=role,
        permission__code=permission_code,
    ).exists()


def get_role_permission_codes(role: Role) -> list[str]:
    """Return sorted permission codes assigned to a role."""
    return list(
        Permission.objects.filter(role_permissions__role=role)
        .order_by("code")
        .values_list("code", flat=True)
    )


def _validate_and_resolve_permissions(
    *, actor_role: Role, permission_codes: list[str]
) -> list[Permission]:
    ensure_permissions_seeded()
    unique_codes = list(dict.fromkeys(code.strip() for code in permission_codes if code.strip()))
    perms_by_code = {
        perm.code: perm for perm in Permission.objects.filter(code__in=unique_codes)
    }
    unknown = [code for code in unique_codes if code not in perms_by_code]
    if unknown:
        joined = ", ".join(unknown)
        raise ValidationError({"permissions": [f"Unknown permission code(s): {joined}."]})

    if actor_role.name != SYSTEM_ROLE_OWNER or not actor_role.is_system:
        actor_codes = set(get_role_permission_codes(actor_role))
        disallowed = [code for code in unique_codes if code not in actor_codes]
        if disallowed:
            raise PermissionDenied(
                "You cannot grant permissions that your own role does not hold."
            )

    return [perms_by_code[code] for code in unique_codes]


@transaction.atomic
def create_custom_role(
    *,
    workspace,
    actor_membership,
    name: str,
    permission_codes: list[str] | None = None,
) -> Role:
    """Create a custom workspace role."""
    cleaned_name = name.strip()
    if Role.objects.filter(workspace=workspace, name__iexact=cleaned_name).exists():
        raise ConflictError("A role with this name already exists in this workspace.")

    actor_rank = actor_membership.role.rank
    role_rank = min(10, max(1, actor_rank - 1))

    perms = []
    if permission_codes:
        perms = _validate_and_resolve_permissions(
            actor_role=actor_membership.role,
            permission_codes=permission_codes,
        )

    try:
        role = Role.objects.create(
            workspace=workspace,
            created_by=actor_membership.user,
            name=cleaned_name,
            is_system=False,
            rank=role_rank,
        )
    except IntegrityError as exc:
        raise ConflictError("A role with this name already exists in this workspace.") from exc

    if perms:
        RolePermission.objects.bulk_create(
            [RolePermission(role=role, permission=perm) for perm in perms],
            ignore_conflicts=True,
        )
    return role


@transaction.atomic
def update_custom_role(*, workspace, actor_membership, role: Role, name: str) -> Role:
    """Rename a custom role."""
    if role.is_system:
        raise PermissionDenied("System roles cannot be renamed.")

    if actor_membership.role.rank <= role.rank and actor_membership.role.name != SYSTEM_ROLE_OWNER:
        raise PermissionDenied("You cannot modify a role at or above your own level.")

    cleaned_name = name.strip()
    if (
        Role.objects.filter(workspace=workspace, name__iexact=cleaned_name)
        .exclude(id=role.id)
        .exists()
    ):
        raise ConflictError("A role with this name already exists in this workspace.")

    role.name = cleaned_name
    role.save(update_fields=["name", "updated_at"])
    return role


@transaction.atomic
def delete_custom_role(*, actor_membership, role: Role) -> None:
    """Soft-delete a custom role if unassigned."""
    if role.is_system:
        raise PermissionDenied("System roles cannot be deleted.")

    if actor_membership.role.rank <= role.rank and actor_membership.role.name != SYSTEM_ROLE_OWNER:
        raise PermissionDenied("You cannot delete a role at or above your own level.")

    from apps.workspaces.models import Membership

    if Membership.objects.filter(role=role, deleted_at__isnull=True).exists():
        raise ConflictError("Cannot delete a role that is still assigned to active members.")

    role.soft_delete()


@transaction.atomic
def replace_role_permissions(
    *,
    actor_membership,
    role: Role,
    permission_codes: list[str],
) -> Role:
    """Replace all permissions on a role."""
    if role.is_system and role.name == SYSTEM_ROLE_OWNER:
        raise PermissionDenied("Owner role permissions cannot be modified.")

    actor_role = actor_membership.role
    if not (actor_role.is_system and actor_role.name == SYSTEM_ROLE_OWNER):
        if role.rank >= actor_role.rank:
            raise PermissionDenied(
                "You cannot modify permissions for a role at or above your own level."
            )

    perms = _validate_and_resolve_permissions(
        actor_role=actor_role,
        permission_codes=permission_codes,
    )

    RolePermission.objects.filter(role=role).delete()
    RolePermission.objects.bulk_create(
        [RolePermission(role=role, permission=perm) for perm in perms],
        ignore_conflicts=True,
    )
    return role
