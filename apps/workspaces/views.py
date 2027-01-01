from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.access.services import role_has_permission
from apps.core.permissions import HasWorkspacePermission

from .models import Invitation, Membership, Workspace
from .serializers import (
    InvitationCreateSerializer,
    InvitationSerializer,
    InvitationTokenSerializer,
    MembershipSerializer,
    MembershipUpdateSerializer,
    WorkspaceCreateSerializer,
    WorkspaceSerializer,
    WorkspaceUpdateSerializer,
)
from .services import (
    accept_invitation,
    cancel_invitation,
    create_invitation,
    create_workspace,
    delete_workspace,
    reject_invitation,
    remove_membership,
    update_membership,
    update_workspace,
)


class WorkspaceListCreateView(generics.ListAPIView):
    """List workspaces the user belongs to, or create a new workspace."""

    permission_classes = [IsAuthenticated]
    serializer_class = WorkspaceSerializer
    search_fields = ("name", "slug")
    ordering_fields = ("name", "created_at")
    ordering = ("-created_at",)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Workspace.objects.none()
        return Workspace.objects.filter(
            workspaces_membership_set__user=self.request.user,
            workspaces_membership_set__status=Membership.Status.ACTIVE,
            workspaces_membership_set__deleted_at__isnull=True,
        ).distinct()

    @extend_schema(summary="List my workspaces", tags=["Workspaces"])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(
        summary="Create workspace",
        request=WorkspaceCreateSerializer,
        responses={201: WorkspaceSerializer},
        tags=["Workspaces"],
    )
    def post(self, request):
        serializer = WorkspaceCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        workspace = create_workspace(
            user=request.user,
            name=data["name"],
            slug=data.get("slug", ""),
            timezone_name=data.get("timezone", "UTC"),
            currency=data.get("currency", "USD"),
        )
        return Response(
            WorkspaceSerializer(workspace, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class WorkspaceDetailView(APIView):
    """Retrieve, update, or soft-delete a workspace where the user is an active member."""

    permission_classes = [IsAuthenticated]

    def _get_workspace_and_membership(self, request, id, permission_code: str):
        membership = (
            Membership.objects.select_related("workspace", "role")
            .filter(
                workspace_id=id,
                user=request.user,
                status=Membership.Status.ACTIVE,
                deleted_at__isnull=True,
                workspace__deleted_at__isnull=True,
            )
            .first()
        )
        if membership is None:
            # Return 404 so callers cannot enumerate workspace IDs they don't belong to.
            from django.http import Http404

            raise Http404("Workspace not found.")

        if not role_has_permission(membership.role, permission_code):
            raise PermissionDenied("You do not have permission to perform this action.")

        return membership.workspace, membership

    @extend_schema(
        summary="Get workspace details",
        responses={200: WorkspaceSerializer},
        tags=["Workspaces"],
    )
    def get(self, request, id):
        workspace, _ = self._get_workspace_and_membership(request, id, "workspace.view")
        return Response(
            WorkspaceSerializer(workspace, context={"request": request}).data,
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        summary="Update workspace settings",
        request=WorkspaceUpdateSerializer,
        responses={200: WorkspaceSerializer},
        tags=["Workspaces"],
    )
    def patch(self, request, id):
        workspace, _ = self._get_workspace_and_membership(request, id, "workspace.update")
        serializer = WorkspaceUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        updated = update_workspace(workspace=workspace, data=serializer.validated_data)
        return Response(
            WorkspaceSerializer(updated, context={"request": request}).data,
            status=status.HTTP_200_OK,
        )

    @extend_schema(summary="Delete workspace", responses={204: None}, tags=["Workspaces"])
    def delete(self, request, id):
        workspace, _ = self._get_workspace_and_membership(request, id, "workspace.delete")
        delete_workspace(workspace=workspace)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MemberListView(generics.ListAPIView):
    """List members in the active workspace."""

    permission_classes = [HasWorkspacePermission]
    required_permission = "member.view"
    serializer_class = MembershipSerializer
    filterset_fields = ("status", "role")
    search_fields = ("user__name", "user__email", "role__name")
    ordering_fields = ("created_at", "status", "user__name")
    ordering = ("created_at",)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Membership.objects.none()
        return Membership.objects.select_related("user", "role").filter(
            workspace=self.request.workspace
        )

    @extend_schema(summary="List workspace members", tags=["Members"])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


class MemberDetailView(APIView):
    """View, update role/status, or remove a workspace member."""

    permission_classes = [HasWorkspacePermission]
    permission_map = {
        "GET": "member.view",
        "PATCH": "member.update",
        "DELETE": "member.remove",
    }

    def _get_member(self, request, id) -> Membership:
        return get_object_or_404(
            Membership.objects.select_related("user", "role"),
            id=id,
            workspace=request.workspace,
        )

    @extend_schema(
        summary="Get workspace member",
        responses={200: MembershipSerializer},
        tags=["Members"],
    )
    def get(self, request, id):
        member = self._get_member(request, id)
        return Response(MembershipSerializer(member).data, status=status.HTTP_200_OK)

    @extend_schema(
        summary="Update member role or status",
        request=MembershipUpdateSerializer,
        responses={200: MembershipSerializer},
        tags=["Members"],
    )
    def patch(self, request, id):
        member = self._get_member(request, id)
        serializer = MembershipUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        updated = update_membership(
            workspace=request.workspace,
            actor_membership=request.membership,
            target_membership=member,
            role_id=serializer.validated_data.get("role_id"),
            status_value=serializer.validated_data.get("status"),
        )
        return Response(MembershipSerializer(updated).data, status=status.HTTP_200_OK)

    @extend_schema(summary="Remove workspace member", responses={204: None}, tags=["Members"])
    def delete(self, request, id):
        member = self._get_member(request, id)
        remove_membership(
            workspace=request.workspace,
            actor_membership=request.membership,
            target_membership=member,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class InvitationListCreateView(generics.ListAPIView):
    """List workspace invitations or send a new invitation."""

    permission_classes = [HasWorkspacePermission]
    permission_map = {"GET": "member.view", "POST": "member.invite"}
    serializer_class = InvitationSerializer
    filterset_fields = ("status", "role")
    search_fields = ("email",)
    ordering_fields = ("created_at", "expires_at", "status")
    ordering = ("-created_at",)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Invitation.objects.none()
        return Invitation.objects.select_related("role").filter(
            workspace=self.request.workspace
        )

    @extend_schema(summary="List workspace invitations", tags=["Invitations"])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(
        summary="Invite user by email",
        request=InvitationCreateSerializer,
        responses={201: InvitationSerializer},
        tags=["Invitations"],
    )
    def post(self, request):
        serializer = InvitationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        invitation = create_invitation(
            workspace=request.workspace,
            actor_membership=request.membership,
            email=serializer.validated_data["email"],
            role_id=serializer.validated_data["role_id"],
        )
        return Response(InvitationSerializer(invitation).data, status=status.HTTP_201_CREATED)


class InvitationDeleteView(APIView):
    """Cancel a pending workspace invitation."""

    permission_classes = [HasWorkspacePermission]
    required_permission = "member.invite"

    @extend_schema(summary="Cancel invitation", responses={204: None}, tags=["Invitations"])
    def delete(self, request, id):
        invitation = get_object_or_404(Invitation, id=id, workspace=request.workspace)
        cancel_invitation(invitation=invitation)
        return Response(status=status.HTTP_204_NO_CONTENT)


class InvitationAcceptView(APIView):
    """Accept a workspace invitation using its token."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Accept invitation",
        request=InvitationTokenSerializer,
        responses={200: MembershipSerializer},
        tags=["Invitations"],
    )
    def post(self, request):
        serializer = InvitationTokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        membership = accept_invitation(
            user=request.user,
            raw_token=serializer.validated_data["token"],
        )
        return Response(MembershipSerializer(membership).data, status=status.HTTP_200_OK)


class InvitationRejectView(APIView):
    """Reject a workspace invitation using its token."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Reject invitation",
        request=InvitationTokenSerializer,
        responses={200: InvitationSerializer},
        tags=["Invitations"],
    )
    def post(self, request):
        serializer = InvitationTokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        invitation = reject_invitation(
            user=request.user,
            raw_token=serializer.validated_data["token"],
        )
        return Response(InvitationSerializer(invitation).data, status=status.HTTP_200_OK)
