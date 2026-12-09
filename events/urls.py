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
