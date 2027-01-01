from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken


class SessionJWTAuthentication(JWTAuthentication):
    """Validate SimpleJWT tokens and ensure the linked device session has not been revoked."""

    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        session_id = validated_token.get("session_id")
        if session_id:
            from apps.accounts.models import Session

            is_active_session = Session.objects.filter(
                id=session_id,
                user_id=user.id,
                revoked_at__isnull=True,
            ).exists()
            if not is_active_session:
                raise InvalidToken("Session has been revoked.")
        return user
