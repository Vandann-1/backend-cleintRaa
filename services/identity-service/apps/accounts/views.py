from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenRefreshView as SimpleJWTTokenRefreshView

from .serializers import (
    AuthResponseSerializer,
    ChangePasswordSerializer,
    DeactivateAccountSerializer,
    ForgotPasswordSerializer,
    LoginSerializer,
    LogoutSerializer,
    RegisterSerializer,
    ResendVerificationSerializer,
    ResetPasswordSerializer,
    UserProfileUpdateSerializer,
    UserSerializer,
    VerifyEmailSerializer,
)
from .services import (
    blacklist_refresh_token,
    change_password,
    deactivate_account,
    login_user,
    register_user,
    request_password_reset,
    resend_verification,
    reset_password,
    verify_email,
)


class RegisterView(APIView):
    """Register a new user account and issue initial JWT tokens."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "auth_register"

    @extend_schema(
        summary="Register user",
        request=RegisterSerializer,
        responses={201: AuthResponseSerializer},
        tags=["Authentication"],
    )
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        user, tokens = register_user(
            email=data["email"],
            full_name=data["full_name"],
            password=data["password"],
            phone=data.get("phone", ""),
            job_title=data.get("job_title", ""),
            timezone_name=data.get("timezone", "UTC"),
        )
        return Response(
            {"user": UserSerializer(user).data, "tokens": tokens},
            status=status.HTTP_201_CREATED,
        )


class LoginView(APIView):
    """Authenticate credentials with Argon2 verification and issue JWT tokens."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "auth_login"

    def get_authenticate_header(self, request) -> str:
        return 'Bearer realm="api"'

    @extend_schema(
        summary="Login user",
        request=LoginSerializer,
        responses={200: AuthResponseSerializer},
        tags=["Authentication"],
    )
    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)

        user = serializer.validated_data["user"]
        tokens = login_user(user=user)
        return Response(
            {"user": UserSerializer(user).data, "tokens": tokens},
            status=status.HTTP_200_OK,
        )


class LogoutView(APIView):
    """Blacklist the provided refresh token."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Logout user",
        request=LogoutSerializer,
        responses={200: dict},
        tags=["Authentication"],
    )
    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        blacklist_refresh_token(raw_refresh=serializer.validated_data["refresh"])
        return Response({"detail": "Successfully logged out."}, status=status.HTTP_200_OK)


@extend_schema(tags=["Authentication"])
class TokenRefreshView(SimpleJWTTokenRefreshView):
    """Rotate refresh token and issue a fresh access token."""


class VerifyEmailView(APIView):
    """Confirm user email using a single-use verification token."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "auth_verify"

    @extend_schema(
        summary="Verify email",
        request=VerifyEmailSerializer,
        responses={200: UserSerializer},
        tags=["Authentication"],
    )
    def post(self, request):
        serializer = VerifyEmailSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = verify_email(raw_token=serializer.validated_data["token"])
        return Response(UserSerializer(user).data, status=status.HTTP_200_OK)


class ResendVerificationView(APIView):
    """Resend verification email (always returns 200 to prevent email enumeration)."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "auth_verify"

    @extend_schema(
        summary="Resend verification email",
        request=ResendVerificationSerializer,
        responses={200: dict},
        tags=["Authentication"],
    )
    def post(self, request):
        serializer = ResendVerificationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        resend_verification(email=serializer.validated_data["email"])
        return Response(
            {"detail": "If the account exists and is unverified, a verification email was sent."},
            status=status.HTTP_200_OK,
        )


class ForgotPasswordView(APIView):
    """Initiate password reset flow (always returns 200 to prevent email enumeration)."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "auth_password_reset"

    @extend_schema(
        summary="Request password reset",
        request=ForgotPasswordSerializer,
        responses={200: dict},
        tags=["Authentication"],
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
    """Complete password reset using single-use token."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "auth_password_reset"

    @extend_schema(
        summary="Reset password",
        request=ResetPasswordSerializer,
        responses={200: dict},
        tags=["Authentication"],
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
    """Change password for the currently authenticated user."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Change password",
        request=ChangePasswordSerializer,
        responses={200: dict},
        tags=["Authentication"],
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


class ProfileView(APIView):
    """Retrieve or update the authenticated user's profile."""

    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Get current user", responses={200: UserSerializer}, tags=["Users"])
    def get(self, request):
        return Response(UserSerializer(request.user).data, status=status.HTTP_200_OK)

    @extend_schema(
        summary="Update current user",
        request=UserProfileUpdateSerializer,
        responses={200: UserSerializer},
        tags=["Users"],
    )
    def patch(self, request):
        serializer = UserProfileUpdateSerializer(
            instance=request.user,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(UserSerializer(request.user).data, status=status.HTTP_200_OK)


class DeactivateAccountView(APIView):
    """Deactivate the authenticated user's account and revoke all active sessions."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Deactivate account",
        request=DeactivateAccountSerializer,
        responses={200: dict},
        tags=["Users"],
    )
    def post(self, request):
        serializer = DeactivateAccountSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        deactivate_account(user=request.user, password=serializer.validated_data["password"])
        return Response({"detail": "Account deactivated."}, status=status.HTTP_200_OK)
