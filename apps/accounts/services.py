import logging
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import update_last_login
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.http import Http404
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from apps.core.utils import generate_secure_token, hash_token, normalize_email

from .models import AccountToken, Session, User
from .tasks import send_email_task

logger = logging.getLogger(__name__)


def _dispatch_email(*, subject: str, message: str, recipient_list: list[str]) -> None:
    """Queue transactional email via Celery with safe fallback in local dev."""
    try:
        send_email_task.delay(subject=subject, message=message, recipient_list=recipient_list)
    except Exception:
        if settings.DEBUG:
            send_mail(
                subject=subject,
                message=message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=recipient_list,
                fail_silently=True,
            )
        else:
            logger.exception("Failed to enqueue transactional email to %s", recipient_list)


def get_user_by_email(email: str) -> User | None:
    return User.objects.filter(email__iexact=normalize_email(email)).first()


def get_valid_account_token(*, raw_token: str, purpose: str) -> AccountToken | None:
    token_hash = hash_token(raw_token.strip())
    return (
        AccountToken.objects.select_related("user")
        .filter(
            token_hash=token_hash,
            purpose=purpose,
            used_at__isnull=True,
            expires_at__gt=timezone.now(),
        )
        .first()
    )


def revoke_all_user_sessions(user: User) -> None:
    """Revoke all active sessions and blacklist all outstanding refresh tokens for a user."""
    now = timezone.now()
    Session.objects.filter(user=user, revoked_at__isnull=True).update(
        revoked_at=now,
        updated_at=now,
    )
    tokens = OutstandingToken.objects.filter(user=user)
    for token in tokens:
        BlacklistedToken.objects.get_or_create(token=token)


@transaction.atomic
def create_account_token(*, user: User, purpose: str, ttl_hours: int = 24) -> str:
    """Create a single-use token, storing only its SHA-256 hash."""
    now = timezone.now()
    AccountToken.objects.filter(
        user=user,
        purpose=purpose,
        used_at__isnull=True,
    ).update(used_at=now)

    raw_token = generate_secure_token(32)
    AccountToken.objects.create(
        user=user,
        purpose=purpose,
        token_hash=hash_token(raw_token),
        expires_at=now + timedelta(hours=ttl_hours),
    )
    return raw_token


def send_verification_email(user: User) -> None:
    """Create an email verification token and dispatch verification email."""
    raw_token = create_account_token(
        user=user,
        purpose=AccountToken.Purpose.EMAIL_VERIFY,
        ttl_hours=24,
    )
    verify_url = f"{settings.FRONTEND_URL.rstrip('/')}/verify-email?token={raw_token}"
    _dispatch_email(
        subject="Verify your ClientEra email address",
        message=(
            f"Hi {user.name},\n\n"
            f"Please verify your email by opening:\n{verify_url}\n\n"
            "This link expires in 24 hours."
        ),
        recipient_list=[user.email],
    )


def send_password_reset_email(user: User) -> None:
    """Create a password reset token and dispatch reset email."""
    raw_token = create_account_token(
        user=user,
        purpose=AccountToken.Purpose.PASSWORD_RESET,
        ttl_hours=2,
    )
    reset_url = f"{settings.FRONTEND_URL.rstrip('/')}/reset-password?token={raw_token}"
    _dispatch_email(
        subject="Reset your ClientEra password",
        message=(
            f"Hi {user.name},\n\n"
            f"Reset your password using this link:\n{reset_url}\n\n"
            "This link expires in 2 hours. If you did not request this, ignore this email."
        ),
        recipient_list=[user.email],
    )


@transaction.atomic
def register_user(*, email: str, name: str, password: str) -> User:
    """Register a new user account and send verification email."""
    try:
        user = User.objects.create_user(
            email=email,
            password=password,
            name=name,
        )
    except IntegrityError as exc:
        raise ValidationError({"email": ["An account with this email already exists."]}) from exc

    send_verification_email(user)
    logger.info("Registered user %s", user.id)
    return user


@transaction.atomic
def login_user(*, user: User, device: str = "", ip: str = "") -> dict[str, str]:
    """Create a tracked Session, update last_login, and issue JWT pair."""
    session = Session.objects.create(
        user=user,
        token_id="pending",
        device=device,
        ip=ip,
    )
    refresh = RefreshToken.for_user(user)
    refresh["session_id"] = str(session.id)
    session.token_id = str(refresh["jti"])
    session.save(update_fields=["token_id", "updated_at"])

    update_last_login(None, user)
    logger.info("User logged in %s (session %s)", user.id, session.id)
    return {
        "access": str(refresh.access_token),
        "refresh": str(refresh),
    }


@transaction.atomic
def refresh_session_tokens(*, raw_refresh: str) -> dict[str, str]:
    """Validate active session, rotate refresh token, and update Session token_id."""
    try:
        old_refresh = RefreshToken(raw_refresh)
    except TokenError as exc:
        raise InvalidToken("Token is invalid or expired.") from exc

    session_id = old_refresh.get("session_id")
    user_id = old_refresh.get("user_id")
    if session_id:
        session = Session.objects.filter(
            id=session_id,
            user_id=user_id,
            revoked_at__isnull=True,
        ).first()
        if session is None:
            raise InvalidToken("Session has been revoked.")

    serializer = TokenRefreshSerializer(data={"refresh": raw_refresh})
    serializer.is_valid(raise_exception=True)
    tokens = serializer.validated_data

    if session_id and "refresh" in tokens:
        new_refresh = RefreshToken(tokens["refresh"])
        Session.objects.filter(id=session_id).update(
            token_id=str(new_refresh["jti"]),
            last_used_at=timezone.now(),
            updated_at=timezone.now(),
        )

    return tokens


@transaction.atomic
def logout_user(*, user: User, raw_refresh: str) -> None:
    """Blacklist the provided refresh token and revoke its tracked Session."""
    try:
        token = RefreshToken(raw_refresh)
    except TokenError as exc:
        raise ValidationError({"refresh": ["Invalid or expired refresh token."]}) from exc

    if str(token.get("user_id")) != str(user.id):
        raise ValidationError({"refresh": ["Refresh token does not belong to the current user."]})

    jti = str(token["jti"])
    session_id = token.get("session_id")

    try:
        token.blacklist()
    except TokenError as exc:
        raise ValidationError({"refresh": ["Invalid or expired refresh token."]}) from exc

    now = timezone.now()
    if session_id:
        Session.objects.filter(id=session_id, user=user, revoked_at__isnull=True).update(
            revoked_at=now,
            updated_at=now,
        )
    else:
        Session.objects.filter(user=user, token_id=jti, revoked_at__isnull=True).update(
            revoked_at=now,
            updated_at=now,
        )


@transaction.atomic
def revoke_session(*, user: User, session_id) -> None:
    """Revoke one active device session owned by user and blacklist its refresh token."""
    session = Session.objects.filter(
        id=session_id,
        user=user,
        revoked_at__isnull=True,
    ).first()
    if session is None:
        raise Http404("Session not found.")

    now = timezone.now()
    session.revoked_at = now
    session.save(update_fields=["revoked_at", "updated_at"])

    for outstanding in OutstandingToken.objects.filter(user=user, jti=session.token_id):
        BlacklistedToken.objects.get_or_create(token=outstanding)


@transaction.atomic
def verify_email(*, raw_token: str) -> User:
    """Verify user email from a valid verification token."""
    token_obj = get_valid_account_token(
        raw_token=raw_token,
        purpose=AccountToken.Purpose.EMAIL_VERIFY,
    )
    if token_obj is None or not token_obj.user.is_active:
        raise ValidationError({"token": ["Invalid or expired verification token."]})

    now = timezone.now()
    token_obj.used_at = now
    token_obj.save(update_fields=["used_at", "updated_at"])

    user = token_obj.user
    if not user.is_verified:
        user.is_verified = True
        user.verified_at = now
        user.save(update_fields=["is_verified", "verified_at", "updated_at"])
    return user


def resend_verification(*, email: str) -> None:
    """Resend verification email without revealing whether the account exists."""
    user = get_user_by_email(email)
    if user and user.is_active and not user.is_verified:
        send_verification_email(user)


def request_password_reset(*, email: str) -> None:
    """Send password reset email without revealing whether the account exists."""
    user = get_user_by_email(email)
    if user and user.is_active:
        send_password_reset_email(user)


@transaction.atomic
def reset_password(*, raw_token: str, new_password: str) -> None:
    """Reset password using a valid token and revoke all active sessions."""
    token_obj = get_valid_account_token(
        raw_token=raw_token,
        purpose=AccountToken.Purpose.PASSWORD_RESET,
    )
    if token_obj is None or not token_obj.user.is_active:
        raise ValidationError({"token": ["Invalid or expired password reset token."]})

    user = token_obj.user
    try:
        validate_password(new_password, user=user)
    except DjangoValidationError as exc:
        raise ValidationError({"new_password": list(exc.messages)}) from exc

    user.set_password(new_password)
    user.save(update_fields=["password", "updated_at"])

    token_obj.used_at = timezone.now()
    token_obj.save(update_fields=["used_at", "updated_at"])
    revoke_all_user_sessions(user)


@transaction.atomic
def change_password(*, user: User, current_password: str, new_password: str) -> None:
    """Change password for an authenticated user and revoke existing sessions."""
    if not user.check_password(current_password):
        raise ValidationError({"current_password": ["Current password is incorrect."]})

    try:
        validate_password(new_password, user=user)
    except DjangoValidationError as exc:
        raise ValidationError({"new_password": list(exc.messages)}) from exc

    user.set_password(new_password)
    user.save(update_fields=["password", "updated_at"])
    revoke_all_user_sessions(user)


@transaction.atomic
def delete_own_account(*, user: User) -> None:
    """Soft-delete / deactivate the authenticated user's account and revoke all sessions."""
    now = timezone.now()
    user.is_active = False
    user.deleted_at = now
    user.save(update_fields=["is_active", "deleted_at", "updated_at"])
    revoke_all_user_sessions(user)
