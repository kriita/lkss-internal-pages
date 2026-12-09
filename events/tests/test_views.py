from datetime import date, timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from events.models import (
    Event,
    EventType,
    EventVisibility,
    Registration,
    RegistrationStatus,
    Reglist,
    ReglistTargetGroup,
)
from groups.models import Group, GroupKind, GroupMembership, Role, RoleAssignment, SystemRule
from members.models import VoicePart
from members.tests.factories import MemberFactory


@pytest.mark.django_db
def test_phase3_routes_require_login(client):
    et = EventType.objects.create(name="Rep", slug="rep")
    now = timezone.now()
    event = Event.objects.create(
        title="Rep",
        event_type=et,
        start_at=now + timedelta(days=1),
        end_at=now + timedelta(days=1, hours=2),
    )
    reglist = Reglist.objects.create(event=event, name="Anmälan: Rep")

    for url in [
        reverse("events:list"),
        reverse("events:create"),
        reverse("events:detail", args=[event.pk]),
        reverse("events:edit", args=[event.pk]),
        reverse("events:rsvp", args=[reglist.pk]),
    ]:
        res = client.get(url) if "svara" not in url else client.post(url, {"status": "yes"})
        assert res.status_code == 302
        assert reverse("account_login") in res.url


@pytest.mark.django_db
def test_event_visibility_and_htmx_filtering(client):
    regular = MemberFactory(is_staff=False)
    board_member = MemberFactory(is_staff=False)
    board = Group.objects.create(name="Styrelse", slug="styrelse", kind=GroupKind.MANUAL)
    GroupMembership.objects.create(group=board, member=board_member)

    rep_type = EventType.objects.create(name="Rep", slug="rep")
    konsert_type = EventType.objects.create(name="Konsert", slug="konsert")
    now = timezone.now()

    public_rep = Event.objects.create(
        title="Tisdagsrep",
        event_type=rep_type,
        start_at=now + timedelta(days=2),
        end_at=now + timedelta(days=2, hours=2),
        visibility=EventVisibility.ALL_MEMBERS,
    )
    past_konsert = Event.objects.create(
        title="Julkonsert",
        event_type=konsert_type,
        start_at=now - timedelta(days=5),
        end_at=now - timedelta(days=5, hours=-2),
        visibility=EventVisibility.ALL_MEMBERS,
    )
    board_event = Event.objects.create(
        title="Styrelsemöte",
        event_type=rep_type,
        start_at=now + timedelta(days=3),
        end_at=now + timedelta(days=3, hours=2),
        visibility=EventVisibility.GROUPS,
    )
    board_event.audience_groups.add(board)

    # Regular member cannot see board_event
    client.force_login(regular)
    assert client.get(reverse("events:detail", args=[public_rep.pk])).status_code == 200
    assert client.get(reverse("events:detail", args=[board_event.pk])).status_code == 404

    list_html = client.get(reverse("events:list")).content.decode("utf-8")
    assert "Tisdagsrep" in list_html
    assert "Styrelsemöte" not in list_html
    assert "Julkonsert" not in list_html

    # HTMX filter by type and past period
    htmx_past = client.get(
        reverse("events:list"),
        {"tid": "tidigare", "typ": "konsert"},
        HTTP_HX_REQUEST="true",
    )
    assert htmx_past.status_code == 200
    past_html = htmx_past.content.decode("utf-8")
    assert "<html" not in past_html
    assert past_konsert.title in past_html
    assert "Tisdagsrep" not in past_html

    # Board member sees board_event
    client.force_login(board_member)
    assert client.get(reverse("events:detail", args=[board_event.pk])).status_code == 200


@pytest.mark.django_db
def test_htmx_rsvp_headcounts_and_deadline_enforcement(client):
    t1_member = MemberFactory(first_name="Oskar", last_name="Tenor", voice_part=VoicePart.T1)
    b2_member = MemberFactory(first_name="Erik", last_name="Bas", voice_part=VoicePart.B2)
    adm_member = MemberFactory(is_staff=False)

    koren = Group.objects.create(
        name="Kören",
        slug="koren",
        kind=GroupKind.DERIVED,
        system_rule=SystemRule.KOREN,
    )
    adm_group = Group.objects.create(
        name="Anmälningslisteadm",
        slug="anmalningslisteadm",
        kind=GroupKind.MANUAL,
    )
    GroupMembership.objects.create(group=adm_group, member=adm_member)

    et = EventType.objects.create(name="Rep", slug="rep")
    now = timezone.now()
    event = Event.objects.create(
        title="Rep med anmälan",
        event_type=et,
        start_at=now + timedelta(days=4),
        end_at=now + timedelta(days=4, hours=2),
    )
    reglist = Reglist.objects.create(
        event=event,
        name="Anmälan: Rep",
        deadline=now + timedelta(days=2),
        admin_group=adm_group,
    )
    ReglistTargetGroup.objects.create(reglist=reglist, group=koren, expected=True)

    client.force_login(t1_member)
    res = client.post(
        reverse("events:rsvp", args=[reglist.pk]),
        {"status": RegistrationStatus.YES, "comment": "Kommer i tid"},
        HTTP_HX_REQUEST="true",
    )
    assert res.status_code == 200
    partial = res.content.decode("utf-8")
    assert "<html" not in partial
    assert "Ditt svar är sparat." in partial
    assert "Kommer i tid" in partial
    assert reglist.voice_part_summary()[VoicePart.T1]["yes"] == 1
    assert b2_member.pk is not None

    # Update existing RSVP to MAYBE
    res2 = client.post(
        reverse("events:rsvp", args=[reglist.pk]),
        {"status": RegistrationStatus.MAYBE, "comment": "Kanske sen"},
        HTTP_HX_REQUEST="true",
    )
    assert res2.status_code == 200
    assert Registration.objects.get(reglist=reglist, member=t1_member).status == (
        RegistrationStatus.MAYBE
    )

    # Passed deadline blocks regular member with 403, allows anmalningslisteadm
    reglist.deadline = now - timedelta(hours=1)
    reglist.save(update_fields=["deadline"])

    late_res = client.post(
        reverse("events:rsvp", args=[reglist.pk]),
        {"status": RegistrationStatus.NO, "comment": ""},
        HTTP_HX_REQUEST="true",
    )
    assert late_res.status_code == 403

    client.force_login(adm_member)
    adm_res = client.post(
        reverse("events:rsvp", args=[reglist.pk]),
        {"status": RegistrationStatus.YES, "comment": "Admin-uppdatering"},
        HTTP_HX_REQUEST="true",
    )
    assert adm_res.status_code == 200


@pytest.mark.django_db
def test_event_create_edit_permissions_and_bundled_reglist(client):
    regular = MemberFactory(is_staff=False)
    cal_admin = MemberFactory(is_staff=False)
    cal_group = Group.objects.create(
        name="Kalendarieadministratörer",
        slug="kalendarieadministratorer",
        kind=GroupKind.MANUAL,
    )
    GroupMembership.objects.create(group=cal_group, member=cal_admin)
    koren = Group.objects.create(
        name="Kören",
        slug="koren",
        kind=GroupKind.DERIVED,
        system_rule=SystemRule.KOREN,
    )
    et = EventType.objects.create(name="Konsert", slug="konsert")

    # Regular member gets 403 on create
    client.force_login(regular)
    assert client.get(reverse("events:create")).status_code == 403

    # Calendar admin (non-staff!) can create an Event with bundled Reglist
    client.force_login(cal_admin)
    start_str = "2027-05-10T18:00"
    end_str = "2027-05-10T21:00"
    create_res = client.post(
        reverse("events:create"),
        {
            "title": "Vårkonsert",
            "event_type": et.pk,
            "start_at": start_str,
            "end_at": end_str,
            "location": "Domkyrkan",
            "visibility": EventVisibility.ALL_MEMBERS,
            "enable_signup": "on",
            "signup_deadline": "2027-05-05T23:59",
            "signup_comment_label": "Klädsel / Notering",
            "signup_target_groups": [koren.pk],
        },
    )
    assert create_res.status_code == 302
    event = Event.objects.get(title="Vårkonsert")
    assert event.reglists.count() == 1
    reglist = event.reglists.first()
    assert reglist.comment_label == "Klädsel / Notering"
    assert reglist.target_groups.filter(group=koren, expected=True).exists()
    assert event.ical_sequence == 0

    # Editing schedule increments ical_sequence
    edit_res = client.post(
        reverse("events:edit", args=[event.pk]),
        {
            "title": "Vårkonsert",
            "event_type": et.pk,
            "start_at": "2027-05-10T19:00",
            "end_at": "2027-05-10T22:00",
            "location": "Domkyrkan",
            "visibility": EventVisibility.ALL_MEMBERS,
            "enable_signup": "on",
            "signup_comment_label": "Klädsel / Notering",
            "signup_target_groups": [koren.pk],
        },
    )
    assert edit_res.status_code == 302
    event.refresh_from_db()
    assert event.ical_sequence == 1


@pytest.mark.django_db
def test_ical_feed_and_legacy_url_and_token_rotation(client):
    member = MemberFactory(legacy_id=42, calendar_token="legacytok1234567")
    deceased = MemberFactory(
        legacy_id=99,
        calendar_token="deadtok123456789",
        deceased_date=date(2022, 1, 1),
    )
    board = Group.objects.create(name="Styrelse", slug="styrelse", kind=GroupKind.MANUAL)
    r_ordf = Role.objects.create(name="Ordförande", slug="ordforande")
    RoleAssignment.objects.create(member=member, role=r_ordf)

    et = EventType.objects.create(name="Rep", slug="rep")
    now = timezone.now()
    rep = Event.objects.create(
        legacy_id=501,
        title="Tisdagsrep",
        event_type=et,
        start_at=now + timedelta(days=2),
        end_at=now + timedelta(days=2, hours=2),
        location="Musicum",
        ical_sequence=3,
    )
    all_day = Event.objects.create(
        title="Körhelg",
        event_type=et,
        start_at=now + timedelta(days=10),
        end_at=now + timedelta(days=11),
        is_all_day=True,
    )
    hidden = Event.objects.create(
        title="Hemligt styrelsemöte",
        event_type=et,
        start_at=now + timedelta(days=4),
        end_at=now + timedelta(days=4, hours=2),
        visibility=EventVisibility.GROUPS,
    )
    hidden.audience_groups.add(board)

    # Anonymous access via new and legacy URLs works
    res = client.get(reverse("events:ical_feed", args=[member.calendar_token]))
    assert res.status_code == 200
    assert res["Content-Type"].startswith("text/calendar")
    body = res.content.decode("utf-8")
    assert "BEGIN:VCALENDAR" in body
    assert f"UID:{rep.legacy_id}@lkss.se" in body
    assert "SEQUENCE:3" in body
    assert "DTSTART;VALUE=DATE:" in body
    assert all_day.title in body
    assert "Hemligt styrelsemöte" not in body

    legacy_res = client.get(reverse("events:legacy_ical_feed", args=[42, "legacytok1234567"]))
    assert legacy_res.status_code == 200
    assert "Tisdagsrep" in legacy_res.content.decode("utf-8")

    # Deceased or invalid token -> 404
    assert (
        client.get(reverse("events:ical_feed", args=[deceased.calendar_token])).status_code == 404
    )
    assert client.get(reverse("events:ical_feed", args=["nonexistent-token"])).status_code == 404

    # Regenerating token invalidates old token
    client.force_login(member)
    client.post(reverse("events:regenerate_token"))
    member.refresh_from_db()
    assert member.calendar_token != "legacytok1234567"
    assert client.get(reverse("events:ical_feed", args=["legacytok1234567"])).status_code == 404
    assert client.get(reverse("events:ical_feed", args=[member.calendar_token])).status_code == 200


@pytest.mark.django_db
def test_home_visibility_delete_permission_form_validation_and_non_htmx_rsvp(client):
    regular = MemberFactory(is_staff=False)
    cal_admin = MemberFactory(is_staff=False)
    board = Group.objects.create(name="Styrelse", slug="styrelse", kind=GroupKind.MANUAL)
    cal_group = Group.objects.create(
        name="Kalendarieadministratörer",
        slug="kalendarieadministratorer",
        kind=GroupKind.MANUAL,
    )
    GroupMembership.objects.create(group=cal_group, member=cal_admin)

    et = EventType.objects.create(name="Rep", slug="rep")
    now = timezone.now()
    open_ev = Event.objects.create(
        title="Öppet rep",
        event_type=et,
        start_at=now + timedelta(days=2),
        end_at=now + timedelta(days=2, hours=2),
        visibility=EventVisibility.ALL_MEMBERS,
    )
    hidden_ev = Event.objects.create(
        title="Hemligt möte",
        event_type=et,
        start_at=now + timedelta(days=3),
        end_at=now + timedelta(days=3, hours=2),
        visibility=EventVisibility.GROUPS,
    )
    hidden_ev.audience_groups.add(board)
    reglist = Reglist.objects.create(event=open_ev, name="Anmälan: Öppet rep")

    # Home dashboard respects event visibility
    client.force_login(regular)
    home_html = client.get(reverse("home")).content.decode("utf-8")
    assert "Öppet rep" in home_html
    assert "Hemligt möte" not in home_html

    # Non-HTMX RSVP redirects to event detail
    rsvp_res = client.post(
        reverse("events:rsvp", args=[reglist.pk]),
        {"status": RegistrationStatus.YES, "comment": "Vanlig POST"},
    )
    assert rsvp_res.status_code == 302
    assert rsvp_res.url == reverse("events:detail", args=[open_ev.pk])

    # Regular member gets 403 on delete
    assert client.post(reverse("events:delete", args=[open_ev.pk])).status_code == 403

    # Calendar admin form validation errors + delete
    client.force_login(cal_admin)
    bad_dates = client.post(
        reverse("events:create"),
        {
            "title": "Fel tid",
            "event_type": et.pk,
            "start_at": "2027-05-10T20:00",
            "end_at": "2027-05-10T18:00",
            "visibility": EventVisibility.ALL_MEMBERS,
        },
    )
    assert bad_dates.status_code == 200
    assert "Sluttiden måste vara efter starttiden." in bad_dates.content.decode("utf-8")

    missing_groups = client.post(
        reverse("events:create"),
        {
            "title": "Saknar grupp",
            "event_type": et.pk,
            "start_at": "2027-05-10T18:00",
            "end_at": "2027-05-10T20:00",
            "visibility": EventVisibility.GROUPS,
        },
    )
    assert missing_groups.status_code == 200
    assert "Välj minst en målgrupp" in missing_groups.content.decode("utf-8")

    del_res = client.post(reverse("events:delete", args=[open_ev.pk]))
    assert del_res.status_code == 302
    assert not Event.objects.filter(pk=open_ev.pk).exists()
