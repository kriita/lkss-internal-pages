from __future__ import annotations

from datetime import date

import pytest

from groups.models import Organ, Role, RoleAssignment
from groups.services import build_positions_overview
from members.tests.factories import MemberFactory


@pytest.mark.django_db
def test_build_positions_overview_vacancy_and_filter():
    member = MemberFactory(first_name="Sven", last_name="Ordf")
    filled_role = Role.objects.create(
        name="Ordförande",
        slug="ordforande",
        short_code="O",
        primary_organ=Organ.STYRELSE,
        expected_seats=1,
    )
    vacant_role = Role.objects.create(
        name="Sekreterare",
        slug="sekreterare",
        short_code="S",
        primary_organ=Organ.STYRELSE,
        expected_seats=1,
    )
    RoleAssignment.objects.create(role=filled_role, member=member, start_date=date(2026, 1, 1))

    full = build_positions_overview(only_vacant=False)
    assert full["standing_role_count"] == 2
    assert full["filled_role_count"] == 1
    assert full["vacant_role_count"] == 1

    only_vacant = build_positions_overview(only_vacant=True)
    styrelse = next(s for s in only_vacant["sections"] if s["organ"] == Organ.STYRELSE)
    role_ids = [
        item["role"].pk for item in [*styrelse["core_roles"], *styrelse["associated_roles"]]
    ]
    assert vacant_role.pk in role_ids
    assert filled_role.pk not in role_ids
