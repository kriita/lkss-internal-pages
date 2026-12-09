from datetime import date

import pytest
from django.core.management import call_command
from django.urls import reverse

from groups.models import Group, GroupKind, Organ, Role, RoleAssignment
from groups.services import build_positions_overview
from members.tests.factories import MemberFactory


@pytest.mark.django_db
def test_positions_requires_login(client):
    res = client.get(reverse("groups:positions"))
    assert res.status_code == 302
    assert reverse("account_login") in res.url


@pytest.mark.django_db
def test_positions_multiorgan_vacancy_rules_and_htmx_filter(client):
    viewer = MemberFactory(first_name="Oskar", last_name="Sångare")
    conductor = MemberFactory(first_name="Astrid", last_name="Dirigent")
    former_archivist = MemberFactory(first_name="Gammal", last_name="Arkivarie")

    r_dir = Role.objects.create(
        name="Dirigent",
        slug="dirigent",
        short_code="D",
        primary_organ=Organ.STYRELSE,
        expected_seats=1,
        sort_order=10,
    )
    r_vd = Role.objects.create(
        name="Vice dirigent",
        slug="vice-dirigent",
        short_code="VD",
        primary_organ=Organ.MUSIKUTSKOTT,
        expected_seats=1,
        sort_order=20,
    )
    r_ls = Role.objects.create(
        name="Styrelseledamot",
        slug="styrelseledamot",
        short_code="LS",
        primary_organ=Organ.STYRELSE,
        expected_seats=2,
        sort_order=30,
    )
    r_ark = Role.objects.create(
        name="Arkivarie",
        slug="arkivarie",
        short_code="A",
        primary_organ=Organ.FRISTAENDE,
        expected_seats=1,
        sort_order=40,
    )
    r_pl = Role.objects.create(
        name="Projektledare",
        slug="projektledare",
        short_code="PL",
        primary_organ=Organ.FRISTAENDE,
        expected_seats=0,
        sort_order=50,
    )
    Role.objects.create(
        name="Gammal nedlagd post",
        slug="gammal-post",
        primary_organ=Organ.FRISTAENDE,
        expected_seats=1,
        is_active_role=False,
        sort_order=60,
    )

    styrelse = Group.objects.create(name="Styrelse", slug="styrelse", kind=GroupKind.DERIVED)
    styrelse.included_roles.add(r_dir, r_ls)

    mu = Group.objects.create(name="Musikutskott", slug="musikutskott", kind=GroupKind.DERIVED)
    mu.included_roles.add(r_dir, r_vd)

    in_group = Group.objects.create(
        name="Intagningsnämnd", slug="intagningsnamnd", kind=GroupKind.DERIVED
    )
    in_group.included_roles.add(r_dir, r_vd)

    RoleAssignment.objects.create(member=conductor, role=r_dir, start_date=date(2026, 1, 1))
    RoleAssignment.objects.create(member=viewer, role=r_ls, start_date=date(2026, 1, 1))
    # Historical-only assignment does NOT fill Arkivarie
    RoleAssignment.objects.create(
        member=former_archivist,
        role=r_ark,
        start_date=date(2023, 1, 1),
        end_date=date(2024, 12, 31),
    )

    client.force_login(viewer)
    res = client.get(reverse("groups:positions"))
    assert res.status_code == 200
    html = res.content.decode("utf-8")

    # Multi-organ presence & vacancy labels
    assert "Styrelse" in html
    assert "Musikutskott" in html
    assert "Intagningsnämnd" in html
    assert html.count("Astrid Dirigent") >= 3
    assert "1 av 2 vakant" in html
    assert "Vakantsatt" in html
    assert "Tillsätts vid behov" in html  # Projektledare (expected_seats=0)
    assert "Gammal nedlagd post" not in html
    assert "Gammal Arkivarie" not in html
    assert r_pl.name in html

    # HTMX ?filter=vakanta returns partial HTML with only vacant standing roles
    htmx_res = client.get(
        reverse("groups:positions"),
        {"filter": "vakanta"},
        HTTP_HX_REQUEST="true",
    )
    assert htmx_res.status_code == 200
    partial = htmx_res.content.decode("utf-8")
    assert "<html" not in partial
    assert "Arkivarie" in partial
    assert "Vice dirigent" in partial
    assert "Styrelseledamot" in partial
    assert "Dirigent" not in partial
    assert "Projektledare" not in partial


@pytest.mark.django_db
def test_seed_dev_follows_arbetsordning_2027_and_has_vacancies(settings):
    settings.DEBUG = True
    call_command("seed_dev")

    assert not Role.objects.filter(name__in=["Inspicient", "Reseansvarig"]).exists()
    overview = build_positions_overview()
    assert overview["standing_role_count"] >= 30
    assert overview["filled_role_count"] >= 15
    assert overview["vacant_role_count"] >= 5
