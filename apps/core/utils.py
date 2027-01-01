import hashlib
import secrets


def generate_secure_token(nbytes: int = 32) -> str:
    """Generate a cryptographically random URL-safe token."""
    return secrets.token_urlsafe(nbytes)


def hash_token(raw_token: str) -> str:
    """Return the SHA-256 hex digest of a raw token so secrets are never stored in plain text."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def normalize_email(email: str) -> str:
    """Canonicalize an email address for case-insensitive matching and uniqueness."""
    return email.strip().lower()


def get_client_ip(request) -> str:
    """Extract client IP address from X-Forwarded-For or REMOTE_ADDR."""
    if request is None:
        return ""
    forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "") or ""


def get_device_label(request) -> str:
    """Extract a concise device label from User-Agent header."""
    if request is None:
        return ""
    user_agent = request.META.get("HTTP_USER_AGENT", "") or ""
    return user_agent[:255]
