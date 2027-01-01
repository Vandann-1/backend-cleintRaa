from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import HasWorkspaceMembership, HasWorkspacePermission

from .models import Permission, Role
from .serializers import (
    MyPermissionsSerializer,
    PermissionSerializer,
    RoleCreateSerializer,
    RolePermissionsReplaceSerializer,
    RoleSerializer,
    RoleUpdateSerializer,
)
from .services import (
    create_custom_role,
    delete_custom_role,
    ensure_permissions_seeded,
    get_role_permission_codes,
    replace_role_permissions,
    update_custom_role,
)


class RoleListCreateView(generics.ListAPIView):
    """List workspace roles or create a custom role."""

    permission_classes = [HasWorkspacePermission]
    permission_map = {"GET": "role.view", "POST": "role.create"}
    serializer_class = RoleSerializer
    filterset_fields = ("is_system",)
    search_fields = ("name",)
    ordering_fields = ("name", "rank", "created_at")
    ordering = ("-rank", "name")

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Role.objects.none()
        return Role.objects.filter(workspace=self.request.workspace)

    @extend_schema(summary="List workspace roles", tags=["Roles & Permissions"])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(
        summary="Create custom role",
        request=RoleCreateSerializer,
        responses={201: RoleSerializer},
        tags=["Roles & Permissions"],
    )
    def post(self, request):
        serializer = RoleCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        role = create_custom_role(
            workspace=request.workspace,
            actor_membership=request.membership,
            name=serializer.validated_data["name"],
            permission_codes=serializer.validated_data.get("permissions", []),
        )
        return Response(RoleSerializer(role).data, status=status.HTTP_201_CREATED)


class RoleDetailView(APIView):
    """Retrieve, rename, or delete a workspace role."""

    permission_classes = [HasWorkspacePermission]
    permission_map = {
        "GET": "role.view",
        "PATCH": "role.update",
        "DELETE": "role.delete",
    }

    def _get_role(self, request, id) -> Role:
        return get_object_or_404(Role, id=id, workspace=request.workspace)

    @extend_schema(
        summary="Get role details",
        responses={200: RoleSerializer},
        tags=["Roles & Permissions"],
    )
    def get(self, request, id):
        role = self._get_role(request, id)
        return Response(RoleSerializer(role).data, status=status.HTTP_200_OK)

    @extend_schema(
        summary="Update custom role",
        request=RoleUpdateSerializer,
        responses={200: RoleSerializer},
        tags=["Roles & Permissions"],
    )
    def patch(self, request, id):
        role = self._get_role(request, id)
        serializer = RoleUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        updated = update_custom_role(
            workspace=request.workspace,
            actor_membership=request.membership,
            role=role,
            name=serializer.validated_data["name"],
        )
        return Response(RoleSerializer(updated).data, status=status.HTTP_200_OK)

    @extend_schema(
        summary="Delete custom role",
        responses={204: None},
        tags=["Roles & Permissions"],
    )
    def delete(self, request, id):
        role = self._get_role(request, id)
        delete_custom_role(actor_membership=request.membership, role=role)
        return Response(status=status.HTTP_204_NO_CONTENT)


class RolePermissionsView(APIView):
    """Replace permissions assigned to a workspace role."""

    permission_classes = [HasWorkspacePermission]
    required_permission = "role.update"

    @extend_schema(
        summary="Replace role permissions",
        request=RolePermissionsReplaceSerializer,
        responses={200: RoleSerializer},
        tags=["Roles & Permissions"],
    )
    def put(self, request, id):
        role = get_object_or_404(Role, id=id, workspace=request.workspace)
        serializer = RolePermissionsReplaceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = replace_role_permissions(
            actor_membership=request.membership,
            role=role,
            permission_codes=serializer.validated_data["permissions"],
        )
        return Response(RoleSerializer(updated).data, status=status.HTTP_200_OK)


class PermissionListView(generics.ListAPIView):
    """List all canonical permission codes."""

    permission_classes = [IsAuthenticated]
    serializer_class = PermissionSerializer
    search_fields = ("code", "description")
    ordering_fields = ("code",)
    ordering = ("code",)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Permission.objects.none()
        ensure_permissions_seeded()
        return Permission.objects.all()

    @extend_schema(summary="List all permission codes", tags=["Roles & Permissions"])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


class MyPermissionsView(APIView):
    """Return the authenticated user's role and permissions in the active workspace."""

    permission_classes = [HasWorkspaceMembership]

    @extend_schema(
        summary="Get my permissions in current workspace",
        responses={200: MyPermissionsSerializer},
        tags=["Roles & Permissions"],
    )
    def get(self, request):
        role = request.membership.role
        codes = get_role_permission_codes(role)
        return Response(
            {
                "workspace_id": str(request.workspace.id),
                "role": RoleSerializer(role).data,
                "permissions": codes,
            },
            status=status.HTTP_200_OK,
        )
