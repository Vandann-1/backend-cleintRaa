from django.urls import path

from .views import (
    MyPermissionsView,
    PermissionListView,
    RoleDetailView,
    RoleListCreateView,
    RolePermissionsView,
)

urlpatterns = [
    path("roles/", RoleListCreateView.as_view(), name="role-list-create"),
    path("roles/<uuid:id>/", RoleDetailView.as_view(), name="role-detail"),
    path("roles/<uuid:id>/permissions/", RolePermissionsView.as_view(), name="role-permissions"),
    path("permissions/", PermissionListView.as_view(), name="permission-list"),
    path("me/permissions/", MyPermissionsView.as_view(), name="my-permissions"),
]
