from django.contrib import admin

from groups.models import Group, GroupMembership, Role, RoleAssignment


class GroupMembershipInline(admin.TabularInline):
    model = GroupMembership
    extra = 0
    autocomplete_fields = ("member",)


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "category", "email_address", "sort_order")
    list_filter = ("category",)
    search_fields = ("name", "slug", "email_address")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(RoleAssignment)
class RoleAssignmentAdmin(admin.ModelAdmin):
    list_display = ("member", "role", "start_date", "end_date")
    list_filter = ("role__category", "role")
    search_fields = ("member__first_name", "member__last_name", "role__name")
    autocomplete_fields = ("member", "role")


@admin.register(Group)
class GroupAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "slug",
        "kind",
        "system_rule",
        "email_address",
        "show_in_matrikel",
        "sort_order",
    )
    list_filter = ("kind", "show_in_matrikel", "system_rule")
    search_fields = ("name", "slug", "email_address", "email_aliases")
    prepopulated_fields = {"slug": ("name",)}
    filter_horizontal = ("included_roles", "included_groups")
    inlines = (GroupMembershipInline,)


@admin.register(GroupMembership)
class GroupMembershipAdmin(admin.ModelAdmin):
    list_display = ("group", "member", "joined_at")
    list_filter = ("group__kind", "group")
    search_fields = ("group__name", "member__first_name", "member__last_name")
    autocomplete_fields = ("group", "member")
