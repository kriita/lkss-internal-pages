"""Root URL configuration for LKSS Internwebb."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth.decorators import login_not_required
from django.db import connection
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import render
from django.urls import include, path
from django.utils import timezone

from events.models import Announcement, Event, EventSlot, Registration, RegistrationStatus
from events.services import (
    can_manage_announcements,
    can_manage_events,
    open_slot_sjungningar_for_member,
    pending_signups_for_member,
    visible_events_for_member,
)


def home_view(request: HttpRequest) -> HttpResponse:
    """Authenticated portal landing page with reminders, upcoming events, and Anslagstavla."""
    now = timezone.now()
    pending_items = pending_signups_for_member(request.user)
    open_slot_items = open_slot_sjungningar_for_member(request.user)

    candidates = Event.objects.filter(start_at__gte=now).order_by("start_at")[:20]
    visible_events = visible_events_for_member(request.user, candidates)[:6]
    visible_ids = [e.pk for e in visible_events]

    expected_event_ids: set[int] = set()
    my_status_by_event: dict[int, tuple[str, str]] = {}
    if visible_ids:
        for reg in Registration.objects.filter(
            member=request.user,
            reglist__event_id__in=visible_ids,
        ).select_related("reglist"):
            if reg.reglist.event_id is not None:
                if reg.expected or reg.status == RegistrationStatus.YES:
                    expected_event_ids.add(reg.reglist.event_id)
                my_status_by_event[reg.reglist.event_id] = (
                    reg.status,
                    reg.get_status_display(),
                )
        for slot in EventSlot.objects.filter(event_id__in=visible_ids, member=request.user):
            expected_event_ids.add(slot.event_id)
            my_status_by_event[slot.event_id] = ("slot", f"Plats {slot.get_voice_part_display()}")

    upcoming_rows = [
        {
            "event": event,
            "is_expected": event.pk in expected_event_ids,
            "status_code": my_status_by_event.get(event.pk, ("", ""))[0],
            "status_label": my_status_by_event.get(event.pk, ("", ""))[1],
        }
        for event in visible_events
    ]

    announcements = list(Announcement.objects.select_related("author")[:10])

    context = {
        "pending_primary": pending_items[:5],
        "pending_overflow": pending_items[5:],
        "pending_total": len(pending_items),
        "open_slot_items": open_slot_items[:5],
        "open_slot_overflow": open_slot_items[5:],
        "open_slot_total": len(open_slot_items),
        "upcoming_rows": upcoming_rows,
        "announcements": announcements,
        "can_manage_announcements": can_manage_announcements(request.user),
        "can_manage_events": can_manage_events(request.user),
    }
    return render(request, "home.html", context)


@login_not_required
def healthz_view(request: HttpRequest) -> JsonResponse:
    """Health check endpoint verifying database connectivity."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("", home_view, name="home"),
    path("healthz/", healthz_view, name="healthz"),
    path("accounts/", include("allauth.urls")),
    path("admin/", admin.site.urls),
    path("", include("members.urls")),
    path("", include("groups.urls")),
    path("", include("events.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
