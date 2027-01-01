from django.urls import path

from .views import (
    InvitationAcceptView,
    InvitationDeleteView,
    InvitationListCreateView,
    InvitationRejectView,
    MemberDetailView,
    MemberListView,
    WorkspaceDetailView,
    WorkspaceListCreateView,
)

urlpatterns = [
    path("workspaces/", WorkspaceListCreateView.as_view(), name="workspace-list-create"),
    path("workspaces/<uuid:id>/", WorkspaceDetailView.as_view(), name="workspace-detail"),
    path("members/", MemberListView.as_view(), name="member-list"),
    path("members/<uuid:id>/", MemberDetailView.as_view(), name="member-detail"),
    path("invitations/", InvitationListCreateView.as_view(), name="invitation-list-create"),
    path("invitations/accept/", InvitationAcceptView.as_view(), name="invitation-accept"),
    path("invitations/reject/", InvitationRejectView.as_view(), name="invitation-reject"),
    path("invitations/<uuid:id>/", InvitationDeleteView.as_view(), name="invitation-delete"),
]
