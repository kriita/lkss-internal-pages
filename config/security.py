from __future__ import annotations

from typing import Any

from django.conf import settings
from django.http import HttpRequest, HttpResponse, JsonResponse


def axes_client_ip(request: HttpRequest) -> str:
    """Resolve client IP safely behind a known number of trusted reverse proxies.

    Reads the right-most ``TRUSTED_PROXY_COUNT`` hop from ``X-Forwarded-For`` so
    left-most client-supplied headers cannot spoof ``django-axes`` lockouts, while
    still isolating individual users behind NPM / Railway / Heroku.
    """
    trusted_count = int(getattr(settings, "TRUSTED_PROXY_COUNT", 0) or 0)
    if trusted_count > 0:
        xff = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if xff:
            parts = [p.strip() for p in xff.split(",") if p.strip()]
            if parts:
                idx = -min(trusted_count, len(parts))
                return parts[idx]
    return request.META.get("REMOTE_ADDR", "127.0.0.1") or "127.0.0.1"


def axes_lockout_response(
    request: HttpRequest,
    credentials: dict[str, Any] | None = None,
    *args: Any,
    **kwargs: Any,
) -> HttpResponse:
    """Return a JSON 429 response for `/api/` lockouts and plain text otherwise."""
    msg = "Kontot är tillfälligt låst efter för många inloggningsförsök. Försök igen om 30 minuter."
    if request.path.startswith("/api/"):
        return JsonResponse({"detail": msg}, status=429)
    return HttpResponse(msg, status=429, content_type="text/plain; charset=utf-8")
