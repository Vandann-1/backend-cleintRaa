from rest_framework.permissions import BasePermission


class IsSelfUser(BasePermission):
    """Ensure the object belongs to the authenticated user."""

    def has_object_permission(self, request, view, obj):
        return getattr(obj, "user_id", None) == request.user.id or obj == request.user
