from django.contrib import admin

from events.models import Event, EventType, Registration, Reglist, ReglistTargetGroup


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


@admin.register(Registration)
class RegistrationAdmin(admin.ModelAdmin):
    list_display = ("reglist", "member", "status", "responded_at")
    list_filter = ("status", "reglist")
    search_fields = ("member__first_name", "member__last_name", "reglist__name")
    autocomplete_fields = ("reglist", "member")
