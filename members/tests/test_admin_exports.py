from datetime import timedelta

import pytest
from django.contrib import admin
from django.test import RequestFactory
from django.urls import reverse
from django.utils import timezone

from events.admin import ReglistAdmin, export_reglist_csv
from events.models import (
    Event,
    EventType,
    Registration,
    RegistrationStatus,
    Reglist,
    ReglistTargetGroup,
)
from groups.admin import GroupAdmin, export_google_groups_csv, export_group_members_csv
from groups.models import Group, GroupKind, SystemRule
from members.admin import MemberAdmin, export_members_csv
from members.models import Member, VoicePart
from members.tests.factories import MemberFactory


@pytest.mark.django_db
def test_admin_csv_and_google_groups_exports():
    rf = RequestFactory()
    staff = MemberFactory(is_staff=True, first_name="Admin", last_name="Person")
    t1 = MemberFactory(
        first_name="Oskar", last_name="Tenor", voice_part=VoicePart.T1, wont_eat="Nötter"
    )
    b2 = MemberFactory(first_name="Erik", last_name="Bas", voice_part=VoicePart.B2)

    req = rf.get("/admin/")
    req.user = staff

    # Member CSV export
    member_admin = MemberAdmin(Member, admin.site)
    m_res = export_members_csv(member_admin, req, Member.objects.all())
    assert m_res.status_code == 200
    assert m_res["Content-Type"].startswith("text/csv")
    m_text = m_res.content.decode("utf-8")
    assert m_text.startswith("\ufeff")
    assert "Oskar" in m_text
    assert "Nötter" in m_text

    # Group resolved & Google Groups CSV export (using derived Kören group)
    koren = Group.objects.create(
        name="Kören",
        slug="koren",
        kind=GroupKind.DERIVED,
        system_rule=SystemRule.KOREN,
        email_address="koren@lkss.se",
    )
    group_admin = GroupAdmin(Group, admin.site)
    g_res = export_group_members_csv(group_admin, req, Group.objects.filter(pk=koren.pk))
    assert "Oskar Tenor" in g_res.content.decode("utf-8")

    gg_res = export_google_groups_csv(group_admin, req, Group.objects.filter(pk=koren.pk))
    gg_text = gg_res.content.decode("utf-8")
    assert "Group Email [Required],Member Email,Member Type,Member Role" in gg_text
    assert f"koren@lkss.se,{t1.email},USER,MEMBER" in gg_text
    assert f"koren@lkss.se,{b2.email},USER,MEMBER" in gg_text

    # Reglist CSV export includes answered + Ej svarat
    et = EventType.objects.create(name="Rep", slug="rep")
    now = timezone.now()
    event = Event.objects.create(
        title="Rep",
        event_type=et,
        start_at=now + timedelta(days=1),
        end_at=now + timedelta(days=1, hours=2),
    )
    rl = Reglist.objects.create(event=event, name="Anmälan: Rep")
    ReglistTargetGroup.objects.create(reglist=rl, group=koren, expected=True)
    Registration.objects.create(
        reglist=rl, member=t1, status=RegistrationStatus.YES, comment="Kommer"
    )

    rl_admin = ReglistAdmin(Reglist, admin.site)
    rl_res = export_reglist_csv(rl_admin, req, Reglist.objects.filter(pk=rl.pk))
    rl_text = rl_res.content.decode("utf-8")
    assert "Oskar Tenor,T1,Anmäld,,Kommer,Nötter" in rl_text
    assert "Erik Bas,B2,Ej svarat" in rl_text


@pytest.mark.django_db
def test_member_inline_create_admin_edit_and_csv_exports(client):
    regular = MemberFactory(is_staff=False)
    matrikel_adm = MemberFactory(is_staff=False)
    adm_group = Group.objects.create(
        name="Matrikeladministratörer",
        slug="matrikeladministratorer",
        kind=GroupKind.MANUAL,
    )
    from groups.models import GroupMembership

    GroupMembership.objects.create(group=adm_group, member=matrikel_adm)

    import json

    # Regular member gets 403
    client.force_login(regular)
    assert client.get(reverse("export_members_csv")).status_code == 403
    assert client.get(reverse("export_google_groups_csv")).status_code == 403
    assert (
        client.post(
            "/api/members/",
            data=json.dumps({"first_name": "Kalle", "last_name": "Körsångare"}),
            content_type="application/json",
        ).status_code
        == 403
    )

    # Matrikeladministratör can create and edit members + download CSVs
    client.force_login(matrikel_adm)
    create_res = client.post(
        "/api/members/",
        data=json.dumps(
            {
                "first_name": "Kalle",
                "last_name": "Körsångare",
                "email": "kalle.ny@lkss.test",
                "voice_part": VoicePart.B1,
                "membership_status": "active",
                "musicum_card_type": "none",
                "is_active": True,
            }
        ),
        content_type="application/json",
    )
    assert create_res.status_code == 200
    created = Member.objects.get(email="kalle.ny@lkss.test")
    assert created.voice_part == VoicePart.B1

    edit_res = client.patch(
        f"/api/members/{created.pk}",
        data=json.dumps(
            {
                "first_name": "Kalle",
                "last_name": "Körsångare",
                "email": "kalle.ny@lkss.test",
                "voice_part": VoicePart.B2,
                "membership_status": "on_leave",
                "musicum_card_type": "choir_issued",
                "musicum_card_number": "K-77",
                "is_active": True,
            }
        ),
        content_type="application/json",
    )
    assert edit_res.status_code == 200
    created.refresh_from_db()
    assert created.voice_part == VoicePart.B2
    assert created.musicum_card_number == "K-77"

    csv_res = client.get(reverse("export_members_csv"))
    assert csv_res.status_code == 200
    assert "Kalle" in csv_res.content.decode("utf-8")

    gg_res = client.get(reverse("export_google_groups_csv"))
    assert gg_res.status_code == 200
    assert gg_res["Content-Type"].startswith("text/csv")


@pytest.mark.django_db
def test_profile_tour_links_to_resa_event(client):
    from groups.models import GroupMembership

    member = MemberFactory(is_staff=False)
    tour = Group.objects.create(name="Uppsalaturné 2027", slug="uppsala-2027", kind=GroupKind.TOUR)
    GroupMembership.objects.create(group=tour, member=member)
    et = EventType.objects.create(name="Resa", slug="resa")
    now = timezone.now()
    resa_event = Event.objects.create(
        title="Vårturné till Uppsala",
        event_type=et,
        start_at=now + timedelta(days=10),
        end_at=now + timedelta(days=12),
        tour_group=tour,
    )

    client.force_login(member)
    data = client.get(f"/api/members/{member.pk}").json()
    assert any(
        t["group_name"] == "Uppsalaturné 2027" and t["event_id"] == resa_event.pk
        for t in data["tours"]
    )
