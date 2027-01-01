from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework.exceptions import AuthenticationFailed

from apps.core.utils import normalize_email

from .models import Session, User


class UserSerializer(serializers.ModelSerializer):
    """Public/self user profile representation."""

    class Meta:
        model = User
        fields = ("id", "email", "name", "is_verified", "is_active", "created_at")
        read_only_fields = fields


class RegisterResponseSerializer(serializers.ModelSerializer):
    """Registration response matching ClientEra API Guide."""

    class Meta:
        model = User
        fields = ("id", "email", "name", "is_verified")
        read_only_fields = fields


class UserUpdateSerializer(serializers.ModelSerializer):
    """Editable profile fields on PATCH /me/."""

    class Meta:
        model = User
        fields = ("name",)

    def validate_name(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Name cannot be blank.")
        return cleaned


class RegisterSerializer(serializers.Serializer):
    """Validate user registration payload."""

    name = serializers.CharField(max_length=150)
    email = serializers.EmailField(max_length=255)
    password = serializers.CharField(
        write_only=True,
        min_length=10,
        trim_whitespace=False,
        style={"input_type": "password"},
    )

    def validate_email(self, value: str) -> str:
        normalized = normalize_email(value)
        if User.objects.filter(email__iexact=normalized).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return normalized

    def validate_name(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Name cannot be blank.")
        return cleaned

    def validate(self, attrs: dict) -> dict:
        candidate = User(email=attrs["email"], name=attrs["name"])
        try:
            validate_password(attrs["password"], user=candidate)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": list(exc.messages)}) from exc
        return attrs


class LoginSerializer(serializers.Serializer):
    """Authenticate email/password credentials."""

    email = serializers.EmailField(max_length=255)
    password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        style={"input_type": "password"},
    )
    device = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")

    def validate(self, attrs: dict) -> dict:
        email = normalize_email(attrs["email"])
        user = authenticate(
            request=self.context.get("request"),
            username=email,
            password=attrs["password"],
        )
        if user is None or not user.is_active:
            raise AuthenticationFailed("Invalid email or password.")
        attrs["user"] = user
        return attrs


class RefreshSerializer(serializers.Serializer):
    refresh = serializers.CharField(required=True, trim_whitespace=True)


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField(required=True, trim_whitespace=True)


class VerifyEmailSerializer(serializers.Serializer):
    token = serializers.CharField(required=True, trim_whitespace=True)


class ResendVerificationSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=255)


class ForgotPasswordSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=255)


class ResetPasswordSerializer(serializers.Serializer):
    token = serializers.CharField(required=True, trim_whitespace=True)
    new_password = serializers.CharField(
        write_only=True,
        min_length=10,
        trim_whitespace=False,
        style={"input_type": "password"},
    )


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        style={"input_type": "password"},
    )
    new_password = serializers.CharField(
        write_only=True,
        min_length=10,
        trim_whitespace=False,
        style={"input_type": "password"},
    )


class SessionSerializer(serializers.ModelSerializer):
    """Active device session representation."""

    is_current = serializers.SerializerMethodField()

    class Meta:
        model = Session
        fields = ("id", "device", "ip", "last_used_at", "created_at", "is_current")
        read_only_fields = fields

    def get_is_current(self, obj: Session) -> bool:
        current_session_id = self.context.get("current_session_id")
        return bool(current_session_id and str(obj.id) == str(current_session_id))


class TokenPairSerializer(serializers.Serializer):
    access = serializers.CharField()
    refresh = serializers.CharField()


class LoginResponseSerializer(serializers.Serializer):
    access = serializers.CharField()
    refresh = serializers.CharField()
    user = UserSerializer()
