from datetime import timedelta

import pytest
from django.contrib import admin
from django.test import RequestFactory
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
from members.tests.test_models import MemberFactory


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
    assert "Oskar Tenor,T1,Kommer,Kommer,Nötter" in rl_text
    assert "Erik Bas,B2,Ej svarat" in rl_text
