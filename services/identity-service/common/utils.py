import hashlib
import secrets


def generate_secure_token(nbytes: int = 32) -> str:
    """Generate a cryptographically random URL-safe token."""
    return secrets.token_urlsafe(nbytes)


def hash_token(raw_token: str) -> str:
    """Return the SHA-256 hex digest of a raw token so raw secrets are never persisted."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def normalize_email(email: str) -> str:
    """Canonicalize an email address for consistent case-insensitive uniqueness."""
    return email.strip().lower()
