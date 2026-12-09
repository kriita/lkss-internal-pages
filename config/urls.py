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

from events.models import Event
from events.services import visible_events_for_member
from groups.services import build_positions_overview
from members.views import _directory_stats


def home_view(request: HttpRequest) -> HttpResponse:
    """Authenticated portal landing page with choir summary and upcoming events."""
    now = timezone.now()
    candidates = Event.objects.filter(start_at__gte=now).order_by("start_at")[:15]
    visible_events = visible_events_for_member(request.user, candidates)[:5]
    positions = build_positions_overview()

    context = {
        **_directory_stats(),
        "upcoming_events": visible_events,
        "vacant_role_count": positions["vacant_role_count"],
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
