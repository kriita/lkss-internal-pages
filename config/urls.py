"""Root URL configuration for LKSS Internwebb."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth.decorators import login_not_required
from django.db import connection
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import render
from django.urls import include, path


def home_view(request: HttpRequest) -> HttpResponse:
    """Authenticated portal landing page placeholder."""
    return render(request, "home.html")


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
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
