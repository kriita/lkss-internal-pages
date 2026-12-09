from django.urls import path

from members import views

app_name = "members"

urlpatterns = [
    path("matrikel/", views.directory_view, name="directory"),
    path("matrikel/ny/", views.member_create_view, name="create"),
    path("matrikel/export/csv/", views.export_members_csv_view, name="export_csv"),
    path(
        "matrikel/export/google-groups/",
        views.export_google_groups_csv_view,
        name="export_google_groups",
    ),
    path("medlemmar/min-profil/", views.my_profile_view, name="my_profile"),
    path("medlemmar/min-profil/redigera/", views.edit_profile_view, name="edit_profile"),
    path("medlemmar/<int:pk>/", views.profile_view, name="profile"),
    path("medlemmar/<int:pk>/redigera/", views.member_admin_edit_view, name="admin_edit"),
]
