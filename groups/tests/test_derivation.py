from datetime import date

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError

from groups.models import (
    Group,
    GroupKind,
    GroupMembership,
    Role,
    RoleAssignment,
    SystemRule,
)
from groups.services import (
    inactive_contract_choir_members,
    is_known_sender,
    members_missing_contract_choir,
    resolve_group_member_ids,
    resolve_group_members,
    resolve_mailing_list_recipients,
)
from members.models import ContactMethod, MembershipStatus, VoicePart
from members.tests.factories import MemberFactory


@pytest.mark.django_db
def test_role_assignment_time_bounds_and_constraint():
    member = MemberFactory()
    role = Role.objects.create(name="Webbmästare", slug="webbmastare")

    past = RoleAssignment.objects.create(
        member=member,
        role=role,
        start_date=date(2024, 1, 1),
        end_date=date(2024, 12, 31),
    )
    current = RoleAssignment.objects.create(
        member=member,
        role=role,
        start_date=date(2026, 1, 1),
        end_date=None,
    )

    assert list(RoleAssignment.objects.active(on_date=date(2024, 6, 1))) == [past]
    assert list(RoleAssignment.objects.active(on_date=date(2026, 6, 1))) == [current]
    assert list(RoleAssignment.objects.historical(on_date=date(2026, 6, 1))) == [past]

    with pytest.raises(IntegrityError):
        RoleAssignment.objects.create(
            member=member,
            role=role,
            start_date=date(2026, 5, 1),
            end_date=date(2026, 4, 1),
        )


@pytest.mark.django_db
def test_multilevel_additive_derivation_and_cycle_safety():
    lead_t1 = MemberFactory(email="t1lead@lkss.test", voice_part=VoicePart.T1)
    conductor = MemberFactory(email="dir@lkss.test", voice_part=VoicePart.DIR)
    former_lead = MemberFactory(email="former@lkss.test", voice_part=VoicePart.T1)

    r_lead_t1 = Role.objects.create(name="Stämledare T1", slug="stamledare-t1")
    r_dir = Role.objects.create(name="Dirigent", slug="dirigent")

    RoleAssignment.objects.create(member=lead_t1, role=r_lead_t1, start_date=date(2026, 1, 1))
    RoleAssignment.objects.create(
        member=former_lead,
        role=r_lead_t1,
        start_date=date(2024, 1, 1),
        end_date=date(2024, 12, 31),
    )
    RoleAssignment.objects.create(member=conductor, role=r_dir, start_date=date(2026, 1, 1))

    stamledare = Group.objects.create(
        name="Stämledare",
        slug="stamledare",
        kind=GroupKind.DERIVED,
    )
    stamledare.included_roles.add(r_lead_t1)

    musikutskott = Group.objects.create(
        name="Musikutskott",
        slug="musikutskott",
        kind=GroupKind.DERIVED,
    )
    musikutskott.included_roles.add(r_dir)
    musikutskott.included_groups.add(stamledare)

    resolved = set(resolve_group_members(musikutskott, on_date=date(2026, 6, 1)))
    assert resolved == {lead_t1, conductor}
    assert former_lead not in resolved

    # Cycle safety: stamledare includes musikutskott back
    stamledare.included_groups.add(musikutskott)
    assert resolve_group_member_ids(musikutskott, on_date=date(2026, 6, 1)) == {
        lead_t1.pk,
        conductor.pk,
    }


@pytest.mark.django_db
def test_system_rules_koren_aktiva_fracktuellt():
    active_t1 = MemberFactory(
        email="active@lkss.test",
        membership_status=MembershipStatus.ACTIVE,
        voice_part=VoicePart.T1,
    )
    on_leave = MemberFactory(
        email="leave@lkss.test",
        membership_status=MembershipStatus.ON_LEAVE,
        voice_part=VoicePart.T1,
    )
    alumnus_ok = MemberFactory(
        email="alumn@lkss.test",
        membership_status=MembershipStatus.ALUMNUS,
        receives_fracktuellt=True,
    )
    alumnus_optout = MemberFactory(
        email="optout@lkss.test",
        membership_status=MembershipStatus.ALUMNUS,
        receives_fracktuellt=False,
    )
    alumnus_none_contact = MemberFactory(
        email="nocontact@lkss.test",
        membership_status=MembershipStatus.ALUMNUS,
        contact_method=ContactMethod.NONE,
    )
    deceased_honorary = MemberFactory(
        email=None,
        membership_status=MembershipStatus.HONORARY,
        deceased_date=date(2022, 1, 1),
    )

    koren = Group.objects.create(
        name="Kören",
        slug="koren",
        kind=GroupKind.DERIVED,
        system_rule=SystemRule.KOREN,
    )
    aktiva = Group.objects.create(
        name="Aktiva",
        slug="aktiva",
        kind=GroupKind.DERIVED,
        system_rule=SystemRule.AKTIVA,
    )
    frack = Group.objects.create(
        name="Fracktuelltmottagare",
        slug="fracktuelltmottagare",
        kind=GroupKind.DERIVED,
        system_rule=SystemRule.FRACKTUELLT,
    )

    assert resolve_group_member_ids(koren) == {active_t1.pk}
    assert resolve_group_member_ids(aktiva) == {active_t1.pk, on_leave.pk}
    assert resolve_group_member_ids(frack) == {active_t1.pk, on_leave.pk, alumnus_ok.pk}
    assert deceased_honorary.pk not in resolve_group_member_ids(frack)
    assert alumnus_optout.pk not in resolve_group_member_ids(frack)
    assert alumnus_none_contact.pk not in resolve_group_member_ids(frack)


@pytest.mark.django_db
def test_mailing_lists_known_sender_and_collision_validation():
    chair = MemberFactory(email="Ordforande.Person@lkss.test")
    MemberFactory(email="singer@lkss.test", voice_part=VoicePart.B1)
    MemberFactory(email="dead@lkss.test", deceased_date=date(2020, 5, 5))

    r_chair = Role.objects.create(
        name="Ordförande",
        slug="ordforande",
        email_address="ordforande@lkss.se",
    )
    RoleAssignment.objects.create(member=chair, role=r_chair)

    koren = Group.objects.create(
        name="Kören",
        slug="koren",
        kind=GroupKind.DERIVED,
        system_rule=SystemRule.KOREN,
        email_address="koren@lkss.se",
        email_aliases="lihkoren@lihkoren.se",
    )
    assert koren.pk is not None

    assert resolve_mailing_list_recipients("ordforande@lkss.se") == ["ordforande.person@lkss.test"]
    assert resolve_mailing_list_recipients("LIHKOREN@lihkoren.se") == [
        "ordforande.person@lkss.test",
        "singer@lkss.test",
    ]
    assert "dead@lkss.test" not in resolve_mailing_list_recipients("koren@lkss.se")

    assert is_known_sender("SINGER@LKSS.TEST") is True
    assert is_known_sender("dead@lkss.test") is False
    assert is_known_sender("stranger@example.com") is False

    colliding = Group(
        name="Krock",
        slug="krock",
        kind=GroupKind.MANUAL,
        email_address="ORDFORANDE@lkss.se",
    )
    with pytest.raises(ValidationError):
        colliding.full_clean()


@pytest.mark.django_db
def test_contract_choir_helper():
    in_choir = MemberFactory(voice_part=VoicePart.T2)
    missing = MemberFactory(voice_part=VoicePart.B2)
    Group.objects.create(
        name="Kören",
        slug="koren",
        kind=GroupKind.DERIVED,
        system_rule=SystemRule.KOREN,
    )
    avtal = Group.objects.create(
        name="Avtalskör 1",
        slug="avtalskor-1",
        kind=GroupKind.CONTRACT_CHOIR,
    )
    GroupMembership.objects.create(group=avtal, member=in_choir)

    assert list(members_missing_contract_choir()) == [missing]

    on_leave_in_avtal = MemberFactory(
        membership_status=MembershipStatus.ON_LEAVE,
        voice_part=VoicePart.B1,
    )
    GroupMembership.objects.create(group=avtal, member=on_leave_in_avtal)
    assert list(inactive_contract_choir_members()) == [on_leave_in_avtal]

    # Duplicate email local-part across Roles is rejected by clean()
    Role.objects.create(name="Kassör", slug="kassor", email_address="kassor@lkss.se")
    dup_role = Role(name="Kassör 2", slug="kassor-2", email_address="KASSOR@lihkoren.se")
    with pytest.raises(ValidationError):
        dup_role.full_clean()
