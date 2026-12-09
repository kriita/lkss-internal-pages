from django.urls import path

from events import views

app_name = "events"

urlpatterns = [
    path("kalender/", views.event_list_view, name="list"),
    path("kalender/ny/", views.event_create_view, name="create"),
    path("kalender/ny-token/", views.regenerate_calendar_token_view, name="regenerate_token"),
    path("kalender/<int:pk>/", views.event_detail_view, name="detail"),
    path("kalender/<int:pk>/redigera/", views.event_edit_view, name="edit"),
    path("kalender/<int:pk>/ta-bort/", views.event_delete_view, name="delete"),
    path("kalender/anmalan/<int:reglist_pk>/svara/", views.rsvp_view, name="rsvp"),
    path(
        "kalender/anmalan/<int:reglist_pk>/ersatt/<int:member_pk>/",
        views.rsvp_substitute_view,
        name="rsvp_substitute",
    ),
    path("kalender/plats/<int:slot_pk>/anmal/", views.slot_claim_view, name="slot_claim"),
    path("kalender/plats/<int:slot_pk>/avanmal/", views.slot_unclaim_view, name="slot_unclaim"),
    path("kalender/<int:event_pk>/plats/lagg-till/", views.slot_add_view, name="slot_add"),
    path("kalender/plats/<int:slot_pk>/ta-bort/", views.slot_delete_view, name="slot_delete"),
    path("anslag/ny/", views.announcement_create_view, name="announcement_create"),
    path("anslag/<int:pk>/redigera/", views.announcement_edit_view, name="announcement_edit"),
    path("anslag/<int:pk>/ta-bort/", views.announcement_delete_view, name="announcement_delete"),
    path(
        "kalender/prenumerera/<str:token>/lkss.ics",
        views.ical_feed_view,
        name="ical_feed",
    ),
    path(
        "icalendar.php/<int:legacy_id>/<str:token>/lkss.ics",
        views.legacy_ical_feed_view,
        name="legacy_ical_feed",
    ),
]
