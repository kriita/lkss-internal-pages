from django.urls import path

from groups import views

app_name = "groups"

urlpatterns = [
    path("poster/", views.positions_view, name="positions"),
]
