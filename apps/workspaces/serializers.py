from rest_framework import serializers

from .models import Invitation, Membership, Workspace


class WorkspaceSerializer(serializers.ModelSerializer):
    """Workspace representation."""

    my_role = serializers.SerializerMethodField()

    class Meta:
        model = Workspace
        fields = (
            "id",
            "name",
            "slug",
            "timezone",
            "currency",
            "my_role",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    def get_my_role(self, obj: Workspace) -> str | None:
        request = self.context.get("request")
        if request is None or not request.user.is_authenticated:
            return None
        membership = (
            Membership.objects.select_related("role")
            .filter(workspace=obj, user=request.user, status=Membership.Status.ACTIVE)
            .first()
        )
        return membership.role.name if membership else None


class WorkspaceCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150)
    slug = serializers.SlugField(max_length=160, required=False, allow_blank=True, default="")
    timezone = serializers.CharField(max_length=64, required=False, default="UTC")
    currency = serializers.CharField(max_length=3, required=False, default="USD")

    def validate_name(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Workspace name cannot be blank.")
        return cleaned

    def validate_currency(self, value: str) -> str:
        cleaned = value.strip().upper()
        if len(cleaned) != 3 or not cleaned.isalpha():
            raise serializers.ValidationError("Currency must be a 3-letter ISO code (e.g. USD).")
        return cleaned


class WorkspaceUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150, required=False)
    slug = serializers.SlugField(max_length=160, required=False)
    timezone = serializers.CharField(max_length=64, required=False)
    currency = serializers.CharField(max_length=3, required=False)

    def validate_name(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Workspace name cannot be blank.")
        return cleaned

    def validate_currency(self, value: str) -> str:
        cleaned = value.strip().upper()
        if len(cleaned) != 3 or not cleaned.isalpha():
            raise serializers.ValidationError("Currency must be a 3-letter ISO code (e.g. USD).")
        return cleaned


class MemberUserSummarySerializer(serializers.Serializer):
    id = serializers.UUIDField()
    email = serializers.EmailField()
    name = serializers.CharField()
    is_verified = serializers.BooleanField()


class MemberRoleSummarySerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    is_system = serializers.BooleanField()


class MembershipSerializer(serializers.ModelSerializer):
    """Workspace member details."""

    user = MemberUserSummarySerializer(read_only=True)
    role = MemberRoleSummarySerializer(read_only=True)

    class Meta:
        model = Membership
        fields = ("id", "workspace_id", "user", "role", "status", "created_at", "updated_at")
        read_only_fields = fields


class MembershipUpdateSerializer(serializers.Serializer):
    role_id = serializers.UUIDField(required=False)
    status = serializers.ChoiceField(choices=Membership.Status.choices, required=False)


class InvitationSerializer(serializers.ModelSerializer):
    """Workspace invitation details."""

    role = MemberRoleSummarySerializer(read_only=True)

    class Meta:
        model = Invitation
        fields = (
            "id",
            "workspace_id",
            "email",
            "role",
            "status",
            "expires_at",
            "created_at",
        )
        read_only_fields = fields


class InvitationCreateSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=255)
    role_id = serializers.UUIDField()


class InvitationTokenSerializer(serializers.Serializer):
    token = serializers.CharField(required=True, trim_whitespace=True)
