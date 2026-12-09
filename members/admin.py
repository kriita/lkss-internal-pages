from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import AdminUserCreationForm, UserChangeForm
from django.db.models import QuerySet
from django.http import HttpRequest, HttpResponse

from config.csv_utils import csv_download_response
from groups.models import RoleAssignment
from members.models import Member

admin.site.site_header = "LKSS Internwebb — Administration"
admin.site.site_title = "LKSS Admin"
admin.site.index_title = "Styrelse- & medlemsadministration"


@admin.action(description="Exportera valda medlemmar till CSV")
def export_members_csv(
    modeladmin: admin.ModelAdmin[Member],
    request: HttpRequest,
    queryset: QuerySet[Member],
) -> HttpResponse:
    headers = [
        "Förnamn",
        "Efternamn",
        "Smeknamn",
        "Stämma",
        "Status",
        "E-post",
        "Mobil",
        "Starttermin",
        "Pärmnummer",
        "Allergier",
        "Musicum-kort",
        "Kortnummer",
        "Avliden",
    ]
    rows = [
        [
            m.first_name,
            m.last_name,
            m.nickname,
            m.voice_part,
            m.get_membership_status_display(),
            m.email or "",
            m.phone_mobile,
            m.start_term,
            m.binder_number or "",
            m.wont_eat,
            m.get_musicum_card_type_display(),
            m.musicum_card_number,
            m.deceased_date.isoformat() if m.deceased_date else "",
        ]
        for m in queryset.order_by("last_name", "first_name")
    ]
    return csv_download_response("lkss-medlemmar.csv", headers, rows)


class MemberCreationForm(AdminUserCreationForm):
    class Meta(AdminUserCreationForm.Meta):
        model = Member
        fields = ("email", "first_name", "last_name")


class MemberChangeForm(UserChangeForm):
    class Meta(UserChangeForm.Meta):
        model = Member
        fields = "__all__"


class RoleAssignmentInline(admin.TabularInline):
    model = RoleAssignment
    extra = 0
    autocomplete_fields = ("role",)


@admin.register(Member)
class MemberAdmin(BaseUserAdmin):
    form = MemberChangeForm
    add_form = MemberCreationForm
    ordering = ("last_name", "first_name")
    list_display = (
        "full_name",
        "email",
        "voice_part",
        "membership_status",
        "musicum_card_type",
        "is_active",
        "is_staff",
    )
    list_filter = (
        "membership_status",
        "voice_part",
        "musicum_card_type",
        "receives_fracktuellt",
        "is_active",
        "is_staff",
    )
    search_fields = ("first_name", "last_name", "nickname", "email", "legacy_username")
    readonly_fields = ("created_at", "updated_at", "last_login")
    inlines = (RoleAssignmentInline,)
    actions = (export_members_csv,)

    fieldsets = (
        (None, {"fields": ("email", "password")}),
        (
            "Personuppgifter",
            {
                "fields": (
                    "first_name",
                    "last_name",
                    "nickname",
                    "title",
                    "photo",
                    "personal_number",
                )
            },
        ),
        (
            "Körstatus",
            {
                "fields": (
                    "membership_status",
                    "voice_part",
                    "start_term",
                    "binder_number",
                    "member_date",
                    "quit_date",
                    "deceased_date",
                )
            },
        ),
        (
            "Kontakt & Utskick",
            {
                "fields": (
                    "phone_mobile",
                    "phone_home",
                    "phone_work",
                    "address_line1",
                    "address_line2",
                    "postal_address",
                    "country",
                    "company",
                    "website",
                    "contact_method",
                    "receives_fracktuellt",
                )
            },
        ),
        (
            "Musicum & Profil",
            {
                "fields": (
                    "musicum_card_type",
                    "musicum_card_number",
                    "wont_eat",
                    "notable_skills",
                    "bio",
                    "calendar_token",
                )
            },
        ),
        (
            "Behörigheter",
            {
                "fields": (
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "groups",
                    "user_permissions",
                )
            },
        ),
        (
            "Historik & Migrering",
            {"fields": ("legacy_id", "legacy_username", "last_login", "created_at", "updated_at")},
        ),
    )

    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "email",
                    "first_name",
                    "last_name",
                    "voice_part",
                    "membership_status",
                    "password1",
                    "password2",
                ),
            },
        ),
    )
