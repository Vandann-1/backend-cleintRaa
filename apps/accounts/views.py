from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.utils import get_client_ip, get_device_label

from .models import Session
from .serializers import (
    ChangePasswordSerializer,
    ForgotPasswordSerializer,
    LoginResponseSerializer,
    LoginSerializer,
    LogoutSerializer,
    RefreshSerializer,
    RegisterResponseSerializer,
    RegisterSerializer,
    ResendVerificationSerializer,
    ResetPasswordSerializer,
    SessionSerializer,
    TokenPairSerializer,
    UserSerializer,
    UserUpdateSerializer,
    VerifyEmailSerializer,
)
from .services import (
    change_password,
    delete_own_account,
    login_user,
    logout_user,
    refresh_session_tokens,
    register_user,
    request_password_reset,
    resend_verification,
    reset_password,
    revoke_session,
    verify_email,
)


class RegisterView(APIView):
    """Create a new user account."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "auth_register"

    @extend_schema(
        summary="Register account",
        request=RegisterSerializer,
        responses={201: RegisterResponseSerializer},
        tags=["Auth"],
    )
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        user = register_user(
            email=data["email"],
            name=data["name"],
            password=data["password"],
        )
        return Response(RegisterResponseSerializer(user).data, status=status.HTTP_201_CREATED)


class LoginView(APIView):
    """Authenticate credentials and return access and refresh JWT tokens."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "auth_login"

    def get_authenticate_header(self, request) -> str:
        return 'Bearer realm="api"'

    @extend_schema(
        summary="Login",
        request=LoginSerializer,
        responses={200: LoginResponseSerializer},
        tags=["Auth"],
    )
    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)

        user = serializer.validated_data["user"]
        device = serializer.validated_data.get("device") or get_device_label(request)
        ip = get_client_ip(request)
        tokens = login_user(user=user, device=device, ip=ip)
        return Response(
            {
                "access": tokens["access"],
                "refresh": tokens["refresh"],
                "user": UserSerializer(user).data,
            },
            status=status.HTTP_200_OK,
        )


class RefreshView(APIView):
    """Rotate refresh token and issue a fresh access token."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get_authenticate_header(self, request) -> str:
        return 'Bearer realm="api"'

    @extend_schema(
        summary="Refresh access token",
        request=RefreshSerializer,
        responses={200: TokenPairSerializer},
        tags=["Auth"],
    )
    def post(self, request):
        serializer = RefreshSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        tokens = refresh_session_tokens(raw_refresh=serializer.validated_data["refresh"])
        return Response(tokens, status=status.HTTP_200_OK)


class LogoutView(APIView):
    """Revoke refresh token and close its session."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Logout",
        request=LogoutSerializer,
        responses={200: dict},
        tags=["Auth"],
    )
    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        logout_user(user=request.user, raw_refresh=serializer.validated_data["refresh"])
        return Response({"detail": "Successfully logged out."}, status=status.HTTP_200_OK)


class VerifyEmailView(APIView):
    """Verify email address with token."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "auth_verify"

    @extend_schema(
        summary="Verify email",
        request=VerifyEmailSerializer,
        responses={200: UserSerializer},
        tags=["Auth"],
    )
    def post(self, request):
        serializer = VerifyEmailSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = verify_email(raw_token=serializer.validated_data["token"])
        return Response(UserSerializer(user).data, status=status.HTTP_200_OK)


class ResendVerificationView(APIView):
    """Resend email verification link."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "auth_verify"

    @extend_schema(
        summary="Resend verification email",
        request=ResendVerificationSerializer,
        responses={200: dict},
        tags=["Auth"],
    )
    def post(self, request):
        serializer = ResendVerificationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        resend_verification(email=serializer.validated_data["email"])
        return Response(
            {
                "detail": (
                    "If an unverified account matches that email, a verification link was sent."
                )
            },
            status=status.HTTP_200_OK,
        )


class ForgotPasswordView(APIView):
    """Send password reset link (same reply whether email exists or not)."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "auth_password_reset"

    @extend_schema(
        summary="Forgot password",
        request=ForgotPasswordSerializer,
        responses={200: dict},
        tags=["Auth"],
    )
    def post(self, request):
        serializer = ForgotPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        request_password_reset(email=serializer.validated_data["email"])
        return Response(
            {"detail": "If an active account matches that email, a reset link has been sent."},
            status=status.HTTP_200_OK,
        )


class ResetPasswordView(APIView):
    """Set a new password with a reset token."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "auth_password_reset"

    @extend_schema(
        summary="Reset password",
        request=ResetPasswordSerializer,
        responses={200: dict},
        tags=["Auth"],
    )
    def post(self, request):
        serializer = ResetPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reset_password(
            raw_token=serializer.validated_data["token"],
            new_password=serializer.validated_data["new_password"],
        )
        return Response({"detail": "Password has been reset."}, status=status.HTTP_200_OK)


class ChangePasswordView(APIView):
    """Change password while logged in."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Change password",
        request=ChangePasswordSerializer,
        responses={200: dict},
        tags=["Auth"],
    )
    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        change_password(
            user=request.user,
            current_password=serializer.validated_data["current_password"],
            new_password=serializer.validated_data["new_password"],
        )
        return Response({"detail": "Password updated successfully."}, status=status.HTTP_200_OK)


class MeView(APIView):
    """View, edit, or delete own account."""

    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Get own account", responses={200: UserSerializer}, tags=["Account"])
    def get(self, request):
        return Response(UserSerializer(request.user).data, status=status.HTTP_200_OK)

    @extend_schema(
        summary="Update own account",
        request=UserUpdateSerializer,
        responses={200: UserSerializer},
        tags=["Account"],
    )
    def patch(self, request):
        serializer = UserUpdateSerializer(
            instance=request.user,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(UserSerializer(request.user).data, status=status.HTTP_200_OK)

    @extend_schema(summary="Delete own account", responses={204: None}, tags=["Account"])
    def delete(self, request):
        delete_own_account(user=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class SessionListView(generics.ListAPIView):
    """List active sessions/devices for the authenticated user."""

    permission_classes = [IsAuthenticated]
    serializer_class = SessionSerializer
    search_fields = ("device", "ip")
    ordering_fields = ("created_at", "last_used_at")
    ordering = ("-last_used_at", "-created_at")

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Session.objects.none()
        return Session.objects.filter(user=self.request.user, revoked_at__isnull=True)

    def get_serializer_context(self):
        context = super().get_serializer_context()
        if self.request.auth and hasattr(self.request.auth, "get"):
            context["current_session_id"] = self.request.auth.get("session_id")
        return context

    @extend_schema(summary="List active sessions", tags=["Account"])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


class SessionDeleteView(APIView):
    """Log out one device session."""

    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Revoke one device session", responses={204: None}, tags=["Account"])
    def delete(self, request, id):
        revoke_session(user=request.user, session_id=id)
        return Response(status=status.HTTP_204_NO_CONTENT)
