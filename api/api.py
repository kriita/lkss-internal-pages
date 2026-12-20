from __future__ import annotations

from django.conf import settings
from ninja import NinjaAPI
from ninja.security import django_auth

from api.announcements import router as announcements_router
from api.auth import router as auth_router
from api.events import router as events_router
from api.gallery import router as gallery_router
from api.home import router as home_router
from api.members import router as members_router
from api.positions import router as positions_router

api = NinjaAPI(
    title="LKSS Internwebb API",
    version="1.0.0",
    auth=django_auth,
    docs_url="/docs" if settings.DEBUG else None,
)

api.add_router("/auth", auth_router)
api.add_router("/home", home_router)
api.add_router("/announcements", announcements_router)
api.add_router("/events", events_router)
api.add_router("/positions", positions_router)
api.add_router("/members", members_router)
api.add_router("/gallery", gallery_router)
