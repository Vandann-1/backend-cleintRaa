import logging
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import update_last_login
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from common.utils import generate_secure_token, hash_token

from .models import AccountToken, User
from .selectors import get_user_by_email, get_valid_account_token

logger = logging.getLogger(__name__)


def issue_jwt_tokens(user: User) -> dict[str, str]:
    """Generate a fresh SimpleJWT access and refresh token pair."""
    refresh = RefreshToken.for_user(user)
    return {
        "access": str(refresh.access_token),
        "refresh": str(refresh),
    }


def revoke_all_user_refresh_tokens(user: User) -> None:
    """Blacklist all outstanding refresh tokens belonging to a user."""
    tokens = OutstandingToken.objects.filter(user=user)
    for token in tokens:
        BlacklistedToken.objects.get_or_create(token=token)


@transaction.atomic
def create_account_token(*, user: User, purpose: str, ttl_hours: int = 24) -> str:
    """Create a single-use token, storing only its SHA-256 hash in PostgreSQL."""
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
    """Create an email verification token and send verification link."""
    raw_token = create_account_token(
        user=user,
        purpose=AccountToken.Purpose.EMAIL_VERIFY,
        ttl_hours=24,
    )
    verify_url = f"{settings.FRONTEND_URL.rstrip('/')}/verify-email?token={raw_token}"
    send_mail(
        subject="Verify your ClientEra email address",
        message=(
            f"Hi {user.full_name},\n\n"
            f"Please verify your email by opening:\n{verify_url}\n\n"
            "This link expires in 24 hours."
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=False,
    )


def send_password_reset_email(user: User) -> None:
    """Create a password reset token and send reset link."""
    raw_token = create_account_token(
        user=user,
        purpose=AccountToken.Purpose.PASSWORD_RESET,
        ttl_hours=2,
    )
    reset_url = f"{settings.FRONTEND_URL.rstrip('/')}/reset-password?token={raw_token}"
    send_mail(
        subject="Reset your ClientEra password",
        message=(
            f"Hi {user.full_name},\n\n"
            f"Reset your password using this link:\n{reset_url}\n\n"
            "This link expires in 2 hours. If you did not request this, ignore this email."
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=False,
    )


@transaction.atomic
def register_user(
    *,
    email: str,
    full_name: str,
    password: str,
    phone: str = "",
    job_title: str = "",
    timezone_name: str = "UTC",
) -> tuple[User, dict[str, str]]:
    """Register a new user, dispatch verification email, and issue JWT tokens."""
    try:
        user = User.objects.create_user(
            email=email,
            password=password,
            full_name=full_name,
            phone=phone,
            job_title=job_title,
            timezone=timezone_name,
        )
    except IntegrityError as exc:
        raise ValidationError({"email": ["An account with this email already exists."]}) from exc

    send_verification_email(user)
    tokens = issue_jwt_tokens(user)
    logger.info("Registered user %s", user.id)
    return user, tokens


def login_user(*, user: User) -> dict[str, str]:
    """Update last login timestamp and issue JWT tokens."""
    update_last_login(None, user)
    tokens = issue_jwt_tokens(user)
    logger.info("User logged in %s", user.id)
    return tokens


def blacklist_refresh_token(*, raw_refresh: str) -> None:
    """Revoke a single refresh token on logout."""
    try:
        token = RefreshToken(raw_refresh)
        token.blacklist()
    except TokenError as exc:
        raise ValidationError({"refresh": ["Invalid or expired refresh token."]}) from exc


@transaction.atomic
def verify_email(*, raw_token: str) -> User:
    """Verify a user's email address from a valid verification token."""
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
    if not user.is_email_verified:
        user.is_email_verified = True
        user.email_verified_at = now
        user.save(update_fields=["is_email_verified", "email_verified_at", "updated_at"])
    return user


def resend_verification(*, email: str) -> None:
    """Resend verification email without revealing whether the account exists."""
    user = get_user_by_email(email)
    if user and user.is_active and not user.is_email_verified:
        send_verification_email(user)


def request_password_reset(*, email: str) -> None:
    """Send password reset email without revealing whether the account exists."""
    user = get_user_by_email(email)
    if user and user.is_active:
        send_password_reset_email(user)


@transaction.atomic
def reset_password(*, raw_token: str, new_password: str) -> None:
    """Reset password using a valid reset token and revoke existing refresh sessions."""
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
    revoke_all_user_refresh_tokens(user)


@transaction.atomic
def change_password(*, user: User, current_password: str, new_password: str) -> None:
    """Change authenticated user's password after verifying current password."""
    if not user.check_password(current_password):
        raise ValidationError({"current_password": ["Current password is incorrect."]})

    try:
        validate_password(new_password, user=user)
    except DjangoValidationError as exc:
        raise ValidationError({"new_password": list(exc.messages)}) from exc

    user.set_password(new_password)
    user.save(update_fields=["password", "updated_at"])
    revoke_all_user_refresh_tokens(user)


@transaction.atomic
def deactivate_account(*, user: User, password: str) -> None:
    """Deactivate user account and revoke all active refresh tokens."""
    if not user.check_password(password):
        raise ValidationError({"password": ["Password is incorrect."]})

    user.is_active = False
    user.deactivated_at = timezone.now()
    user.save(update_fields=["is_active", "deactivated_at", "updated_at"])
    revoke_all_user_refresh_tokens(user)
