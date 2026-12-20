from django.contrib import admin
from django.db.models import QuerySet
from django.http import HttpRequest, HttpResponse

from config.csv_utils import csv_download_response
from groups.models import Group, GroupMembership, Role, RoleAssignment
from groups.services import GroupResolver
from members.models import Member


@admin.action(description="Exportera lösta gruppmedlemmar till CSV")
def export_group_members_csv(
    modeladmin: admin.ModelAdmin[Group],
    request: HttpRequest,
    queryset: QuerySet[Group],
) -> HttpResponse:
    resolver = GroupResolver()
    all_members = {m.pk: m for m in Member.objects.all().order_by("last_name", "first_name")}
    headers = ["Grupp", "Typ", "Namn", "Stämma", "E-post", "Mobil"]
    rows = []
    for group in queryset.order_by("sort_order", "name"):
        mids = resolver.member_ids(group.pk)
        members_list = sorted(
            (all_members[mid] for mid in mids if mid in all_members),
            key=lambda m: (m.last_name, m.first_name),
        )
        for member in members_list:
            rows.append(
                [
                    group.name,
                    group.get_kind_display(),
                    member.full_name,
                    member.voice_part,
                    member.email or "",
                    member.phone_mobile,
                ]
            )
    return csv_download_response("lkss-gruppmedlemmar.csv", headers, rows)


@admin.action(description="Exportera för Google Groups-import (CSV)")
def export_google_groups_csv(
    modeladmin: admin.ModelAdmin[Group],
    request: HttpRequest,
    queryset: QuerySet[Group],
) -> HttpResponse:
    resolver = GroupResolver()
    headers = ["Group Email [Required]", "Member Email", "Member Type", "Member Role"]
    rows = []
    for group in queryset.order_by("sort_order", "name"):
        if not group.email_address:
            continue
        for email in resolver.mailing_list_recipients(group.email_address):
            rows.append([group.email_address, email, "USER", "MEMBER"])
    return csv_download_response("lkss-google-groups.csv", headers, rows)


class GroupMembershipInline(admin.TabularInline):
    model = GroupMembership
    extra = 0
    autocomplete_fields = ("member",)


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "short_code",
        "primary_organ",
        "expected_seats",
        "is_active_role",
        "category",
        "email_address",
        "sort_order",
    )
    list_filter = ("primary_organ", "is_active_role", "category")
    search_fields = ("name", "slug", "short_code", "email_address")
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
    actions = (export_group_members_csv, export_google_groups_csv)


@admin.register(GroupMembership)
class GroupMembershipAdmin(admin.ModelAdmin):
    list_display = ("group", "member", "joined_at")
    list_filter = ("group__kind", "group")
    search_fields = ("group__name", "member__first_name", "member__last_name")
    autocomplete_fields = ("group", "member")
