from datetime import date, timedelta
from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from events.models import (
    Event,
    EventType,
    Registration,
    RegistrationStatus,
    Reglist,
)
from groups.models import (
    Group,
    GroupKind,
    GroupMembership,
    Role,
    RoleAssignment,
    SystemRule,
)
from members.models import MembershipStatus, MusicumCardType, VoicePart
from members.tests.factories import MemberFactory


@pytest.mark.django_db
def test_phase2_routes_require_login(client):
    member = MemberFactory()
    for url in [
        reverse("members:directory"),
        reverse("members:my_profile"),
        reverse("members:edit_profile"),
        reverse("members:profile", args=[member.pk]),
    ]:
        res = client.get(url)
        assert res.status_code == 302
        assert reverse("account_login") in res.url


@pytest.mark.django_db
@pytest.mark.parametrize(
    "status",
    [MembershipStatus.ACTIVE, MembershipStatus.ON_LEAVE, MembershipStatus.ALUMNUS],
)
def test_active_on_leave_and_alumnus_can_access_matrikel(client, status):
    member = MemberFactory(membership_status=status)
    client.force_login(member)
    res = client.get(reverse("members:directory"))
    assert res.status_code == 200
    assert "Matrikel" in res.content.decode("utf-8")


@pytest.mark.django_db
def test_directory_stats_sections_and_htmx_search(client):
    viewer = MemberFactory(
        first_name="Oskar",
        last_name="Bergström",
        voice_part=VoicePart.T1,
        notable_skills="Piano, arrangering",
    )
    on_leave = MemberFactory(
        first_name="Johan",
        last_name="Tjänstledig",
        membership_status=MembershipStatus.ON_LEAVE,
        voice_part=VoicePart.B1,
        nickname="Jonte",
    )
    Group.objects.create(
        name="Kören",
        slug="koren",
        kind=GroupKind.DERIVED,
        system_rule=SystemRule.KOREN,
    )
    Group.objects.create(
        name="Aktiva",
        slug="aktiva",
        kind=GroupKind.DERIVED,
        system_rule=SystemRule.AKTIVA,
    )
    Group.objects.create(
        name="Stämma T1",
        slug="stamma-t1",
        kind=GroupKind.DERIVED,
        system_rule=SystemRule.STAMMA_T1,
        show_in_matrikel=True,
        sort_order=10,
    )

    client.force_login(viewer)
    full_res = client.get(reverse("members:directory"))
    html = full_res.content.decode("utf-8")
    assert "Kören: 1" in html
    assert "Aktiva totalt: 2" in html
    assert "Stämma T1" in html
    assert "Oskar Bergström" in html

    # HTMX live search returns partial without <html> wrapper
    htmx_res = client.get(
        reverse("members:directory"),
        {"q": "Jonte"},
        HTTP_HX_REQUEST="true",
    )
    assert htmx_res.status_code == 200
    partial = htmx_res.content.decode("utf-8")
    assert "<html" not in partial
    assert on_leave.full_name in partial
    assert "Oskar Bergström" not in partial

    # Search also matches notable_skills
    skill_res = client.get(
        reverse("members:directory"),
        {"q": "arrangering"},
        HTTP_HX_REQUEST="true",
    )
    assert "Oskar Bergström" in skill_res.content.decode("utf-8")


@pytest.mark.django_db
def test_profile_kjamiz_sections_and_gdpr_privacy(client):
    viewer = MemberFactory(is_staff=False)
    staff = MemberFactory(is_staff=True)
    target = MemberFactory(
        first_name="Freja",
        last_name="Lindström",
        phone_mobile="070-123 45 67",
        personal_number="19990101-1234",
        musicum_card_type=MusicumCardType.CHOIR_ISSUED,
        musicum_card_number="LKSS-777",
        wont_eat="Gluten",
        notable_skills="Ljudteknik",
    )

    role = Role.objects.create(name="Webbmästare", slug="webbmastare")
    old_role = Role.objects.create(name="Kassör", slug="kassor")
    RoleAssignment.objects.create(member=target, role=role, start_date=date(2026, 1, 1))
    RoleAssignment.objects.create(
        member=target,
        role=old_role,
        start_date=date(2023, 1, 1),
        end_date=date(2024, 12, 31),
    )

    tour = Group.objects.create(
        name="Wales 2019", slug="wales-2019", kind=GroupKind.TOUR, year=2019
    )
    GroupMembership.objects.create(group=tour, member=target)

    et = EventType.objects.create(name="Rep", slug="rep")
    now = timezone.now()
    upcoming = Event.objects.create(
        title="Framtida rep",
        event_type=et,
        start_at=now + timedelta(days=3),
        end_at=now + timedelta(days=3, hours=2),
    )
    reglist = Reglist.objects.create(event=upcoming, name="Anmälan: Framtida rep")
    Registration.objects.create(reglist=reglist, member=target, status=RegistrationStatus.YES)

    # Another non-staff member sees public Kjamiz info & Swish, but NEVER private fields
    client.force_login(viewer)
    other_res = client.get(reverse("members:profile", args=[target.pk]))
    other_html = other_res.content.decode("utf-8")
    assert other_res.status_code == 200
    assert "Swisha Freja" in other_html
    assert "Webbmästare" in other_html
    assert "Kassör" in other_html
    assert "Wales 2019" in other_html
    assert "Framtida rep" in other_html
    assert "Gluten" in other_html
    assert "19990101-1234" not in other_html
    assert "LKSS-777" not in other_html
    assert target.calendar_token not in other_html

    # Target viewing own profile sees private fields, no self-Swish button
    client.force_login(target)
    own_res = client.get(reverse("members:profile", args=[target.pk]))
    own_html = own_res.content.decode("utf-8")
    assert "Swisha Freja" not in own_html
    assert "19990101-1234" in own_html
    assert "LKSS-777" in own_html
    assert target.calendar_token in own_html

    # Staff admin also sees private fields
    client.force_login(staff)
    staff_res = client.get(reverse("members:profile", args=[target.pk]))
    assert "19990101-1234" in staff_res.content.decode("utf-8")


@pytest.mark.django_db
def test_self_edit_updates_allowed_fields_and_ignores_privileged_fields(client):
    member = MemberFactory(
        first_name="Kalle",
        last_name="Anka",
        membership_status=MembershipStatus.ACTIVE,
        voice_part=VoicePart.T1,
        is_staff=False,
        is_superuser=False,
    )
    client.force_login(member)

    res = client.post(
        reverse("members:edit_profile"),
        {
            "first_name": "Karl",
            "last_name": "Anka",
            "nickname": "Kalle",
            "phone_mobile": "070-999 88 77",
            "country": "Sverige",
            "contact_method": "email",
            "wont_eat": "Skaldjur",
            "notable_skills": "Basgitarr",
            # Attempted privilege escalation must be ignored by ModelForm
            "is_staff": "on",
            "is_superuser": "on",
            "membership_status": MembershipStatus.HONORARY,
            "voice_part": VoicePart.B2,
        },
    )
    assert res.status_code == 302
    assert res.url == reverse("members:profile", args=[member.pk])

    member.refresh_from_db()
    assert member.first_name == "Karl"
    assert member.wont_eat == "Skaldjur"
    assert member.notable_skills == "Basgitarr"
    assert member.is_staff is False
    assert member.is_superuser is False
    assert member.membership_status == MembershipStatus.ACTIVE
    assert member.voice_part == VoicePart.T1

    # Oversized valid image (>5 MB) is rejected by clean_photo()
    buf = BytesIO()
    Image.new("RGB", (10, 10), color="red").save(buf, format="JPEG")
    padded_jpeg = buf.getvalue() + b"\x00" * (5 * 1024 * 1024 + 1)
    big_file = SimpleUploadedFile("big.jpg", padded_jpeg, content_type="image/jpeg")
    err_res = client.post(
        reverse("members:edit_profile"),
        {
            "first_name": "Karl",
            "last_name": "Anka",
            "country": "Sverige",
            "contact_method": "email",
            "photo": big_file,
        },
    )
    assert err_res.status_code == 200
    assert "högst 5 MB" in err_res.content.decode("utf-8")


@pytest.mark.django_db
def test_styled_allauth_pages_render(client):
    assert client.get(reverse("account_login")).status_code == 200
    assert client.get(reverse("account_reset_password")).status_code == 200
    assert client.get(reverse("account_signup")).status_code == 200

    member = MemberFactory()
    client.force_login(member)
    assert client.get(reverse("account_change_password")).status_code == 200
    assert client.get(reverse("home")).status_code == 200


@pytest.mark.django_db
def test_email_password_login_flow(client):
    member = MemberFactory(email="logincheck@lkss.test")
    member.set_password("devpass123")
    member.save(update_fields=["password"])

    res = client.post(
        reverse("account_login"),
        {"login": "logincheck@lkss.test", "password": "devpass123"},
    )
    assert res.status_code == 302
    assert res.url == reverse("home")
    assert client.get(reverse("home")).status_code == 200

    client.logout()
    bad_res = client.post(
        reverse("account_login"),
        {"login": "wrong@lkss.test", "password": "devpass123"},
    )
    assert bad_res.status_code == 200
    assert "/accounts/login/code/" not in bad_res.content.decode("utf-8")


@pytest.mark.django_db
def test_inactive_login_blocked_and_password_reset_sends_email(client, mailoutbox):
    deceased = MemberFactory(
        email="avliden@lkss.test",
        membership_status=MembershipStatus.HONORARY,
        deceased_date=date(2024, 1, 10),
    )
    deceased.set_password("devpass123")
    deceased.save(update_fields=["password"])

    # Deceased/inactive member cannot log in to /
    res = client.post(
        reverse("account_login"),
        {"login": "avliden@lkss.test", "password": "devpass123"},
    )
    assert res.url != reverse("home") if res.status_code == 302 else True
    assert client.get(reverse("home")).status_code == 302

    # Migrated member with unusable password can onboard via password reset
    migrated = MemberFactory(email="migrated@lkss.test")
    migrated.set_unusable_password()
    migrated.save(update_fields=["password"])

    reset_res = client.post(
        reverse("account_reset_password"),
        {"email": "migrated@lkss.test"},
    )
    assert reset_res.status_code == 302
    assert len(mailoutbox) == 1
    assert "migrated@lkss.test" in mailoutbox[0].to

    # my_profile redirects and deceased honorary profile renders † Avliden without Swish
    client.force_login(migrated)
    my_res = client.get(reverse("members:my_profile"))
    assert my_res.status_code == 302
    assert my_res.url == reverse("members:profile", args=[migrated.pk])

    dead_profile = client.get(reverse("members:profile", args=[deceased.pk])).content.decode(
        "utf-8"
    )
    assert "† Avliden" in dead_profile
    assert "Hedersmedlem" in dead_profile
    assert "Swisha" not in dead_profile
