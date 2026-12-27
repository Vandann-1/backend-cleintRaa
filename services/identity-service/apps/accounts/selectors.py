from django.utils import timezone

from common.utils import hash_token, normalize_email

from .models import AccountToken, User


def get_user_by_email(email: str) -> User | None:
    """Return a user matching normalized email, or None if not found."""
    return User.objects.filter(email__iexact=normalize_email(email)).first()


def get_valid_account_token(*, raw_token: str, purpose: str) -> AccountToken | None:
    """Look up an unused, unexpired token by SHA-256 hash and purpose."""
    token_hash = hash_token(raw_token)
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
