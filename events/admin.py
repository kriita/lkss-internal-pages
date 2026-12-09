from django.contrib import admin
from django.db.models import QuerySet
from django.http import HttpRequest, HttpResponse

from config.csv_utils import csv_download_response
from events.models import Event, EventType, Registration, Reglist, ReglistTargetGroup
from groups.services import resolve_group_member_ids
from members.models import Member


@admin.action(description="Exportera anmälningslista till CSV")
def export_reglist_csv(
    modeladmin: admin.ModelAdmin[Reglist],
    request: HttpRequest,
    queryset: QuerySet[Reglist],
) -> HttpResponse:
    headers = [
        "Anmälningslista",
        "Namn",
        "Stämma",
        "Svar",
        "Kommentar",
        "Allergier / Specialkost",
        "E-post",
        "Mobil",
    ]
    rows = []
    for reglist in queryset.order_by("deadline", "name"):
        registrations = list(
            reglist.registrations.select_related("member").order_by(
                "member__last_name", "member__first_name"
            )
        )
        responded_ids = {reg.member_id for reg in registrations}
        for reg in registrations:
            rows.append(
                [
                    reglist.name,
                    reg.member.full_name,
                    reg.member.voice_part,
                    reg.get_status_display(),
                    reg.comment,
                    reg.member.wont_eat,
                    reg.member.email or "",
                    reg.member.phone_mobile,
                ]
            )

        expected_ids: set[int] = set()
        for target in reglist.target_groups.filter(expected=True).select_related("group"):
            expected_ids |= resolve_group_member_ids(target.group)
        unanswered_ids = expected_ids - responded_ids
        if unanswered_ids:
            for m in Member.objects.filter(
                id__in=unanswered_ids, deceased_date__isnull=True
            ).order_by("last_name", "first_name"):
                rows.append(
                    [
                        reglist.name,
                        m.full_name,
                        m.voice_part,
                        "Ej svarat",
                        "",
                        m.wont_eat,
                        m.email or "",
                        m.phone_mobile,
                    ]
                )
    return csv_download_response("lkss-anmalningar.csv", headers, rows)


class ReglistInline(admin.StackedInline):
    model = Reglist
    extra = 0
    show_change_link = True


class ReglistTargetGroupInline(admin.TabularInline):
    model = ReglistTargetGroup
    extra = 0
    autocomplete_fields = ("group",)


class RegistrationInline(admin.TabularInline):
    model = Registration
    extra = 0
    autocomplete_fields = ("member",)


@admin.register(EventType)
class EventTypeAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "color")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ("title", "event_type", "start_at", "end_at", "location", "visibility")
    list_filter = ("event_type", "visibility", "is_all_day")
    search_fields = ("title", "description", "location")
    filter_horizontal = ("audience_groups",)
    autocomplete_fields = ("created_by",)
    inlines = (ReglistInline,)


@admin.register(Reglist)
class ReglistAdmin(admin.ModelAdmin):
    list_display = ("name", "event", "deadline", "admin_group")
    list_filter = ("admin_group",)
    search_fields = ("name", "description", "event__title")
    autocomplete_fields = ("event", "admin_group")
    inlines = (ReglistTargetGroupInline, RegistrationInline)
    actions = (export_reglist_csv,)


@admin.register(Registration)
class RegistrationAdmin(admin.ModelAdmin):
    list_display = ("reglist", "member", "status", "responded_at")
    list_filter = ("status", "reglist")
    search_fields = ("member__first_name", "member__last_name", "reglist__name")
    autocomplete_fields = ("reglist", "member")
