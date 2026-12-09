from django.urls import path

from members import views

app_name = "members"

urlpatterns = [
    path("matrikel/", views.directory_view, name="directory"),
    path("medlemmar/min-profil/", views.my_profile_view, name="my_profile"),
    path("medlemmar/min-profil/redigera/", views.edit_profile_view, name="edit_profile"),
    path("medlemmar/<int:pk>/", views.profile_view, name="profile"),
]
