import secrets
from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.text import slugify
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.access.constants import SYSTEM_ROLE_OWNER
from apps.access.models import Role
from apps.access.services import provision_system_roles
from apps.accounts.tasks import send_email_task
from apps.core.errors import ConflictError
from apps.core.utils import generate_secure_token, hash_token, normalize_email

from .models import Invitation, Membership, Workspace


def _send_invitation_email(*, invitation: Invitation, raw_token: str) -> None:
    accept_url = f"{settings.FRONTEND_URL.rstrip('/')}/invitations/accept?token={raw_token}"
    subject = f"You have been invited to {invitation.workspace.name} on ClientEra"
    message = (
        f"You have been invited to join {invitation.workspace.name} "
        f"as {invitation.role.name}.\n\n"
        f"Accept invitation:\n{accept_url}\n\n"
        "This invitation expires in 7 days."
    )
    try:
        send_email_task.delay(
            subject=subject,
            message=message,
            recipient_list=[invitation.email],
        )
    except Exception:
        if settings.DEBUG:
            send_mail(
                subject=subject,
                message=message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[invitation.email],
                fail_silently=True,
            )


def _generate_unique_slug(name: str, explicit_slug: str = "") -> str:
    if explicit_slug:
        cleaned = slugify(explicit_slug)
        if not cleaned:
            raise ValidationError({"slug": ["Slug must contain valid URL characters."]})
        if Workspace.objects.filter(slug=cleaned).exists():
            raise ConflictError("A workspace with this slug already exists.")
        return cleaned

    base = slugify(name) or "workspace"
    candidate = base[:150]
    if not Workspace.objects.filter(slug=candidate).exists():
        return candidate

    for _ in range(10):
        suffix = secrets.token_hex(3)
        numbered = f"{base[:140]}-{suffix}"
        if not Workspace.objects.filter(slug=numbered).exists():
            return numbered
    raise ConflictError("Could not allocate a unique workspace slug.")


@transaction.atomic
def create_workspace(
    *,
    user,
    name: str,
    slug: str = "",
    timezone_name: str = "UTC",
    currency: str = "USD",
) -> Workspace:
    """Create a workspace, provision system roles, and assign the creator as Owner."""
    resolved_slug = _generate_unique_slug(name, slug)
    try:
        workspace = Workspace.objects.create(
            name=name.strip(),
            slug=resolved_slug,
            timezone=timezone_name.strip() or "UTC",
            currency=currency.strip().upper(),
            created_by=user,
        )
    except IntegrityError as exc:
        raise ConflictError("A workspace with this slug already exists.") from exc

    roles = provision_system_roles(workspace=workspace, created_by=user)
    Membership.objects.create(
        workspace=workspace,
        user=user,
        role=roles[SYSTEM_ROLE_OWNER],
        status=Membership.Status.ACTIVE,
        created_by=user,
    )
    return workspace


@transaction.atomic
def update_workspace(*, workspace: Workspace, data: dict) -> Workspace:
    """Update workspace settings."""
    updated_fields: list[str] = []

    if "name" in data:
        workspace.name = data["name"].strip()
        updated_fields.append("name")

    if "slug" in data:
        new_slug = slugify(data["slug"])
        if not new_slug:
            raise ValidationError({"slug": ["Slug must contain valid URL characters."]})
        if Workspace.objects.filter(slug=new_slug).exclude(id=workspace.id).exists():
            raise ConflictError("A workspace with this slug already exists.")
        workspace.slug = new_slug
        updated_fields.append("slug")

    if "timezone" in data:
        workspace.timezone = data["timezone"].strip()
        updated_fields.append("timezone")

    if "currency" in data:
        workspace.currency = data["currency"].strip().upper()
        updated_fields.append("currency")

    if updated_fields:
        updated_fields.append("updated_at")
        workspace.save(update_fields=updated_fields)
    return workspace


@transaction.atomic
def delete_workspace(*, workspace: Workspace) -> None:
    """Soft-delete a workspace."""
    workspace.soft_delete()


def _is_system_owner_role(role: Role) -> bool:
    return role.is_system and role.name == SYSTEM_ROLE_OWNER


def _assert_not_last_owner(*, workspace: Workspace, target_membership: Membership) -> None:
    if not _is_system_owner_role(target_membership.role):
        return
    owner_count = Membership.objects.filter(
        workspace=workspace,
        status=Membership.Status.ACTIVE,
        role__is_system=True,
        role__name=SYSTEM_ROLE_OWNER,
    ).count()
    if owner_count <= 1:
        raise ConflictError("A workspace must always keep at least one Owner.")


@transaction.atomic
def update_membership(
    *,
    workspace: Workspace,
    actor_membership: Membership,
    target_membership: Membership,
    role_id=None,
    status_value: str | None = None,
) -> Membership:
    """Update a workspace member's role or status while enforcing hierarchy and Owner invariants."""
    actor_role = actor_membership.role
    if _is_system_owner_role(target_membership.role) and not _is_system_owner_role(actor_role):
        raise PermissionDenied("Only an Owner can modify an Owner membership.")

    updated_fields: list[str] = []

    if role_id is not None:
        new_role = Role.objects.filter(id=role_id, workspace=workspace).first()
        if new_role is None:
            raise ValidationError({"role_id": ["Role does not belong to this workspace."]})
        if new_role.rank > actor_role.rank:
            raise PermissionDenied("Nobody can assign a role higher than their own.")
        if new_role.id != target_membership.role_id:
            _assert_not_last_owner(workspace=workspace, target_membership=target_membership)
            target_membership.role = new_role
            updated_fields.append("role")

    if status_value is not None and status_value != target_membership.status:
        if status_value == Membership.Status.INACTIVE:
            _assert_not_last_owner(workspace=workspace, target_membership=target_membership)
        target_membership.status = status_value
        updated_fields.append("status")

    if updated_fields:
        updated_fields.append("updated_at")
        target_membership.save(update_fields=updated_fields)

    return target_membership


@transaction.atomic
def remove_membership(
    *,
    workspace: Workspace,
    actor_membership: Membership,
    target_membership: Membership,
) -> None:
    """Remove (soft-delete) a member from a workspace."""
    if _is_system_owner_role(target_membership.role) and not _is_system_owner_role(
        actor_membership.role
    ):
        raise PermissionDenied("Only an Owner can remove an Owner from the workspace.")

    _assert_not_last_owner(workspace=workspace, target_membership=target_membership)

    now = timezone.now()
    target_membership.status = Membership.Status.INACTIVE
    target_membership.deleted_at = now
    target_membership.save(update_fields=["status", "deleted_at", "updated_at"])


@transaction.atomic
def create_invitation(
    *,
    workspace: Workspace,
    actor_membership: Membership,
    email: str,
    role_id,
) -> Invitation:
    """Invite a user by email into a workspace."""
    normalized_email = normalize_email(email)
    role = Role.objects.filter(id=role_id, workspace=workspace).first()
    if role is None:
        raise ValidationError({"role_id": ["Role does not belong to this workspace."]})

    if role.rank > actor_membership.role.rank:
        raise PermissionDenied("Nobody can invite with a role higher than their own.")

    already_member = Membership.objects.filter(
        workspace=workspace,
        user__email__iexact=normalized_email,
        status=Membership.Status.ACTIVE,
    ).exists()
    if already_member:
        raise ConflictError("This user is already an active member of the workspace.")

    now = timezone.now()
    Invitation.objects.filter(
        workspace=workspace,
        email__iexact=normalized_email,
        status=Invitation.Status.PENDING,
        expires_at__lte=now,
    ).update(status=Invitation.Status.CANCELLED, cancelled_at=now, updated_at=now)

    if Invitation.objects.filter(
        workspace=workspace,
        email__iexact=normalized_email,
        status=Invitation.Status.PENDING,
        expires_at__gt=now,
    ).exists():
        raise ConflictError("A pending invitation already exists for this email.")

    raw_token = generate_secure_token(32)
    invitation = Invitation.objects.create(
        workspace=workspace,
        created_by=actor_membership.user,
        email=normalized_email,
        role=role,
        token_hash=hash_token(raw_token),
        expires_at=now + timedelta(days=7),
        status=Invitation.Status.PENDING,
    )
    _send_invitation_email(invitation=invitation, raw_token=raw_token)
    return invitation


@transaction.atomic
def cancel_invitation(*, invitation: Invitation) -> None:
    """Cancel a pending invitation."""
    if invitation.status != Invitation.Status.PENDING:
        raise ConflictError("Only pending invitations can be cancelled.")

    now = timezone.now()
    invitation.status = Invitation.Status.CANCELLED
    invitation.cancelled_at = now
    invitation.deleted_at = now
    invitation.save(update_fields=["status", "cancelled_at", "deleted_at", "updated_at"])


def _get_pending_invitation_by_token(raw_token: str) -> Invitation:
    invitation = (
        Invitation.objects.select_related("workspace", "role")
        .filter(
            token_hash=hash_token(raw_token.strip()),
            status=Invitation.Status.PENDING,
            expires_at__gt=timezone.now(),
            workspace__deleted_at__isnull=True,
        )
        .first()
    )
    if invitation is None:
        raise ValidationError({"token": ["Invalid or expired invitation token."]})
    return invitation


@transaction.atomic
def accept_invitation(*, user, raw_token: str) -> Membership:
    """Accept an invitation and create/reactivate workspace membership."""
    invitation = _get_pending_invitation_by_token(raw_token)
    if normalize_email(user.email) != normalize_email(invitation.email):
        raise PermissionDenied("This invitation was sent to a different email address.")

    now = timezone.now()
    existing = Membership.all_objects.filter(
        user=user,
        workspace=invitation.workspace,
    ).first()

    if existing is not None:
        if existing.deleted_at is None and existing.status == Membership.Status.ACTIVE:
            raise ConflictError("You are already an active member of this workspace.")
        existing.role = invitation.role
        existing.status = Membership.Status.ACTIVE
        existing.deleted_at = None
        existing.save(update_fields=["role", "status", "deleted_at", "updated_at"])
        membership = existing
    else:
        membership = Membership.objects.create(
            workspace=invitation.workspace,
            user=user,
            role=invitation.role,
            status=Membership.Status.ACTIVE,
            created_by=invitation.created_by,
        )

    invitation.status = Invitation.Status.ACCEPTED
    invitation.accepted_at = now
    invitation.save(update_fields=["status", "accepted_at", "updated_at"])
    return membership


@transaction.atomic
def reject_invitation(*, user, raw_token: str) -> Invitation:
    """Reject a pending invitation."""
    invitation = _get_pending_invitation_by_token(raw_token)
    if normalize_email(user.email) != normalize_email(invitation.email):
        raise PermissionDenied("This invitation was sent to a different email address.")

    invitation.status = Invitation.Status.REJECTED
    invitation.rejected_at = timezone.now()
    invitation.save(update_fields=["status", "rejected_at", "updated_at"])
    return invitation
