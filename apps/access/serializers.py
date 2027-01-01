from rest_framework import serializers

from .models import Permission, Role
from .services import get_role_permission_codes


class PermissionSerializer(serializers.ModelSerializer):
    """Canonical permission definition."""

    class Meta:
        model = Permission
        fields = ("id", "code", "description")
        read_only_fields = fields


class RoleSerializer(serializers.ModelSerializer):
    """Workspace role with its granted permission codes."""

    permissions = serializers.SerializerMethodField()

    class Meta:
        model = Role
        fields = ("id", "name", "is_system", "rank", "permissions", "created_at", "updated_at")
        read_only_fields = fields

    def get_permissions(self, obj: Role) -> list[str]:
        return get_role_permission_codes(obj)


class RoleCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=80)
    permissions = serializers.ListField(
        child=serializers.CharField(max_length=100),
        required=False,
        default=list,
    )

    def validate_name(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Role name cannot be blank.")
        return cleaned


class RoleUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=80)

    def validate_name(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Role name cannot be blank.")
        return cleaned


class RolePermissionsReplaceSerializer(serializers.Serializer):
    permissions = serializers.ListField(
        child=serializers.CharField(max_length=100),
        allow_empty=True,
    )


class MyPermissionsSerializer(serializers.Serializer):
    workspace_id = serializers.UUIDField()
    role = RoleSerializer()
    permissions = serializers.ListField(child=serializers.CharField())
