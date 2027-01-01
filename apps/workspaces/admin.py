from django.contrib import admin

from .models import Invitation, Membership, Workspace


@admin.register(Workspace)
class WorkspaceAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "timezone", "currency", "created_by", "created_at")
    search_fields = ("name", "slug")


@admin.register(Membership)
class MembershipAdmin(admin.ModelAdmin):
    list_display = ("user", "workspace", "role", "status", "created_at")
    list_filter = ("status",)
    search_fields = ("user__email", "workspace__name")


@admin.register(Invitation)
class InvitationAdmin(admin.ModelAdmin):
    list_display = ("email", "workspace", "role", "status", "expires_at", "created_at")
    list_filter = ("status",)
    search_fields = ("email", "workspace__name")
