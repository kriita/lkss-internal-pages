from django.urls import path

from groups import views

app_name = "groups"

urlpatterns = [
    path("poster/", views.positions_view, name="positions"),
    path("poster/<int:role_pk>/redigera/", views.role_edit_view, name="role_edit"),
    path("poster/<int:role_pk>/tillsatt/", views.role_assign_view, name="role_assign"),
    path(
        "poster/mandat/<int:assignment_pk>/avsluta/",
        views.assignment_end_view,
        name="assignment_end",
    ),
]
