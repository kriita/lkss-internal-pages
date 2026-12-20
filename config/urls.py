"""Root URL configuration for LKSS Internwebb."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth.decorators import login_not_required
from django.db import connection
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.urls import include, path, re_path
from django.views.generic import RedirectView

from api.api import api
from events import views as event_views
from members import views as member_views


@login_not_required
def spa_index_view(request: HttpRequest) -> HttpResponse:
    """Serve the built React + MUI single-page application."""
    index_path = settings.BASE_DIR / "static" / "spa" / "index.html"
    if not index_path.exists():
        return HttpResponse(
            "Frontend SPA is not built yet. Run `pnpm build` in frontend/ or use Vite dev server.",
            status=503,
            content_type="text/plain; charset=utf-8",
        )
    return HttpResponse(
        index_path.read_text(encoding="utf-8"), content_type="text/html; charset=utf-8"
    )


@login_not_required
def healthz_view(request: HttpRequest) -> JsonResponse:
    """Health check endpoint verifying database connectivity."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("healthz/", healthz_view, name="healthz"),
    path(
        "favicon.ico",
        login_not_required(RedirectView.as_view(url="/static/images/favicon.png", permanent=False)),
        name="favicon",
    ),
    path("api/", api.urls),
    path("accounts/", include("allauth.urls")),
    path("admin/", admin.site.urls),
    # Direct download / feed endpoints
    path(
        "kalender/prenumerera/<str:token>/lkss.ics",
        event_views.ical_feed_view,
        name="ical_feed",
    ),
    path(
        "icalendar.php/<int:legacy_id>/<str:token>/lkss.ics",
        event_views.legacy_ical_feed_view,
        name="legacy_ical_feed",
    ),
    path(
        "kalender/reglist/<int:reglist_id>/export/csv/",
        event_views.export_single_reglist_csv_view,
        name="export_reglist_csv",
    ),
    path("matrikel/export/csv/", member_views.export_members_csv_view, name="export_members_csv"),
    path(
        "matrikel/export/google-groups/",
        member_views.export_google_groups_csv_view,
        name="export_google_groups_csv",
    ),
    # React SPA catch-all routes
    path("", spa_index_view, name="home"),
    re_path(
        r"^(?:logga-in|kalender|matrikel|medlemmar|poster|fotogalleri)(?:/.*)?$",
        spa_index_view,
    ),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
