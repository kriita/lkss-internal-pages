from __future__ import annotations

import random
from datetime import date, timedelta
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from faker import Faker

from events.models import (
    Event,
    EventType,
    EventVisibility,
    Registration,
    RegistrationStatus,
    Reglist,
    ReglistTargetGroup,
)
from groups.models import (
    Group,
    GroupKind,
    GroupMembership,
    Role,
    RoleAssignment,
    RoleCategory,
    SystemRule,
)
from members.models import (
    ContactMethod,
    Member,
    MembershipStatus,
    MusicumCardType,
    VoicePart,
)

DEV_PASSWORD = "devpass123"

ROLES_SPEC = [
    (
        "ordforande-styrelse",
        "Ordförande, styrelse",
        RoleCategory.ELECTED,
        "ordforande@lkss.test",
        10,
    ),
    ("ordforande-vice", "Ordförande, vice", RoleCategory.ELECTED, "viceordforande@lkss.test", 20),
    ("sekreterare", "Sekreterare", RoleCategory.ELECTED, "sekreterare@lkss.test", 30),
    ("kassor", "Kassör", RoleCategory.ELECTED, "kassor@lkss.test", 40),
    ("styrelseledamot", "Styrelseledamot", RoleCategory.ELECTED, "", 50),
    ("dirigent", "Dirigent", RoleCategory.ELECTED, "dirigent@lkss.test", 60),
    ("dirigent-1-vice", "Dirigent, 1 vice", RoleCategory.ELECTED, "", 70),
    ("stamledare-t1", "Stämledare T1", RoleCategory.ELECTED, "", 80),
    ("stamledare-t2", "Stämledare T2", RoleCategory.ELECTED, "", 81),
    ("stamledare-b1", "Stämledare B1", RoleCategory.ELECTED, "", 82),
    ("stamledare-b2", "Stämledare B2", RoleCategory.ELECTED, "", 83),
    ("webbmastare", "Webbmästare", RoleCategory.TECHNICAL, "webbmaster@lkss.test", 90),
    ("webbgruppsmedlem", "Webbgruppsmedlem", RoleCategory.TECHNICAL, "", 95),
    ("klubbmastare", "Klubbmästare", RoleCategory.ELECTED, "klubbmastare@lkss.test", 100),
    ("notbibliotekarie", "Notbibliotekarie", RoleCategory.ELECTED, "", 110),
    ("informationschef", "Informationschef", RoleCategory.ELECTED, "info@lkss.test", 120),
    ("personalintendent", "Personalintendent", RoleCategory.ELECTED, "", 130),
    ("revisor", "Revisor", RoleCategory.ELECTED, "", 140),
]

SYSTEM_GROUPS_SPEC = [
    ("koren", "Kören", SystemRule.KOREN, "koren@lkss.test", "lihkoren@lihkoren.test", False, 10),
    ("aktiva", "Aktiva", SystemRule.AKTIVA, "aktiva@lkss.test", "", False, 20),
    ("stamma-t1", "Stämma T1", SystemRule.STAMMA_T1, "t1@lkss.test", "", True, 30),
    ("stamma-t2", "Stämma T2", SystemRule.STAMMA_T2, "t2@lkss.test", "", True, 31),
    ("stamma-b1", "Stämma B1", SystemRule.STAMMA_B1, "b1@lkss.test", "", True, 32),
    ("stamma-b2", "Stämma B2", SystemRule.STAMMA_B2, "b2@lkss.test", "", True, 33),
    ("tjanstlediga", "Tjänstlediga", SystemRule.TJANSTLEDIGA, "", "", True, 40),
    ("gamlingar", "Gamlingar", SystemRule.GAMLINGAR, "gamlingar@lkss.test", "", True, 50),
    (
        "hedersmedlemmar",
        "Hedersmedlemmar",
        SystemRule.HEDERSMEDLEMMAR,
        "heders@lkss.test",
        "",
        True,
        60,
    ),
    (
        "fracktuelltmottagare",
        "Fracktuelltmottagare",
        SystemRule.FRACKTUELLT,
        "",
        "",
        False,
        70,
    ),
]

DERIVED_GROUPS_SPEC = [
    (
        "dirigenter",
        "Dirigenter",
        "dirigenter@lkss.test",
        True,
        25,
        ["dirigent", "dirigent-1-vice"],
        [],
    ),
    (
        "stamledare",
        "Stämledare",
        "stamledare@lkss.test",
        False,
        26,
        ["stamledare-t1", "stamledare-t2", "stamledare-b1", "stamledare-b2"],
        [],
    ),
    (
        "styrelse",
        "Styrelse",
        "styrelse@lkss.test",
        True,
        27,
        [
            "ordforande-styrelse",
            "ordforande-vice",
            "sekreterare",
            "kassor",
            "styrelseledamot",
            "dirigent",
        ],
        [],
    ),
    (
        "webbgrupp",
        "Webbgrupp",
        "webb@lkss.test",
        False,
        80,
        ["webbmastare", "webbgruppsmedlem"],
        [],
    ),
    (
        "musikutskott",
        "Musikutskott",
        "mu@lkss.test",
        False,
        81,
        ["dirigent", "dirigent-1-vice", "notbibliotekarie"],
        ["stamledare"],
    ),
    (
        "verkstallande-utskott",
        "Verkställande utskott",
        "vu@lkss.test",
        False,
        82,
        [
            "ordforande-vice",
            "sekreterare",
            "kassor",
            "dirigent",
            "informationschef",
            "klubbmastare",
        ],
        [],
    ),
    (
        "kalendarieadministratorer",
        "Kalendarieadministratörer",
        "",
        False,
        90,
        ["ordforande-vice", "sekreterare", "dirigent", "klubbmastare", "informationschef"],
        ["webbgrupp", "stamledare"],
    ),
    (
        "anmalningslisteadm",
        "Anmälningslisteadm",
        "",
        False,
        91,
        ["ordforande-vice", "sekreterare", "personalintendent", "dirigent"],
        ["webbgrupp", "stamledare"],
    ),
    (
        "matrikeladministratorer",
        "Matrikeladministratörer",
        "",
        False,
        92,
        ["personalintendent", "sekreterare"],
        ["webbgrupp"],
    ),
]


class Command(BaseCommand):
    help = "Seed synthetic Swedish development data (zero real PII)."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Delete existing members, groups, roles, and events before seeding.",
        )

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        if not settings.DEBUG:
            raise CommandError("seed_dev får endast köras när DEBUG=True.")

        if options["reset"]:
            self.stdout.write("Rensar befintlig utvecklingsdata...")
            Registration.objects.all().delete()
            ReglistTargetGroup.objects.all().delete()
            Reglist.objects.all().delete()
            Event.objects.all().delete()
            EventType.objects.all().delete()
            GroupMembership.objects.all().delete()
            RoleAssignment.objects.all().delete()
            Group.objects.all().delete()
            Role.objects.all().delete()
            Member.objects.all().delete()

        fake = Faker("sv_SE")
        Faker.seed(2027)
        rng = random.Random(2027)

        members_by_key = self._seed_members(fake, rng)
        roles = self._seed_roles()
        groups = self._seed_groups(members_by_key)
        self._seed_role_assignments(members_by_key, roles)
        self._seed_events_and_reglists(members_by_key, groups, rng)

        self.stdout.write(self.style.SUCCESS("Syntetisk utvecklingsdata skapad!"))
        self.stdout.write(f"  Inloggning (lösenord: {DEV_PASSWORD}):")
        self.stdout.write("    - webbmaster@lkss.test (Superadmin + Webbmästare)")
        self.stdout.write("    - sangare@lkss.test (Aktiv sångare T1)")
        self.stdout.write("    - gamling@lkss.test (Gamling / Alumn)")

    def _seed_members(self, fake: Faker, rng: random.Random) -> dict[str, Member]:
        result: dict[str, Member] = {}

        def upsert_member(
            email: str | None,
            *,
            first_name: str,
            last_name: str,
            membership_status: str,
            voice_part: str = "",
            is_staff: bool = False,
            is_superuser: bool = False,
            deceased_date: date | None = None,
            receives_fracktuellt: bool = True,
            musicum_card_type: str = MusicumCardType.NONE,
            musicum_card_number: str = "",
            start_term: str = "2024h",
            binder_number: int | None = None,
            wont_eat: str = "",
            notable_skills: str = "",
            legacy_username: str = "",
        ) -> Member:
            if email:
                member, created = Member.objects.get_or_create(
                    email=email,
                    defaults={
                        "first_name": first_name,
                        "last_name": last_name,
                        "membership_status": membership_status,
                        "voice_part": voice_part,
                        "is_staff": is_staff,
                        "is_superuser": is_superuser,
                        "is_active": deceased_date is None,
                        "deceased_date": deceased_date,
                        "receives_fracktuellt": receives_fracktuellt,
                        "musicum_card_type": musicum_card_type,
                        "musicum_card_number": musicum_card_number,
                        "start_term": start_term,
                        "binder_number": binder_number,
                        "phone_mobile": f"070-555 {rng.randint(10, 99)} {rng.randint(10, 99)}",
                        "postal_address": "582 22 Linköping",
                        "wont_eat": wont_eat,
                        "notable_skills": notable_skills,
                        "legacy_username": legacy_username,
                    },
                )
            else:
                member, created = Member.objects.get_or_create(
                    first_name=first_name,
                    last_name=last_name,
                    deceased_date=deceased_date,
                    defaults={
                        "email": None,
                        "membership_status": membership_status,
                        "voice_part": voice_part,
                        "is_active": False,
                        "receives_fracktuellt": False,
                        "start_term": start_term,
                        "contact_method": ContactMethod.NONE,
                    },
                )
            if created and email:
                member.set_password(DEV_PASSWORD)
                member.save(update_fields=["password"])
            return member

        # 3 predictable dev accounts
        result["webbmaster"] = upsert_member(
            "webbmaster@lkss.test",
            first_name="Freja",
            last_name="Lindström",
            membership_status=MembershipStatus.ACTIVE,
            voice_part=VoicePart.T2,
            is_staff=True,
            is_superuser=True,
            musicum_card_type=MusicumCardType.CHOIR_ISSUED,
            musicum_card_number="LKSS-101",
            start_term="2023h",
            binder_number=101,
            notable_skills="Django, Python, ljudteknik",
            legacy_username="freli01",
        )
        result["sangare"] = upsert_member(
            "sangare@lkss.test",
            first_name="Oskar",
            last_name="Bergström",
            membership_status=MembershipStatus.ACTIVE,
            voice_part=VoicePart.T1,
            musicum_card_type=MusicumCardType.PERSONAL,
            start_term="2025h",
            binder_number=102,
            wont_eat="Nötter",
            legacy_username="oskbe02",
        )
        result["gamling"] = upsert_member(
            "gamling@lkss.test",
            first_name="Henrik",
            last_name="Ekström",
            membership_status=MembershipStatus.ALUMNUS,
            voice_part=VoicePart.B1,
            start_term="2014h",
            binder_number=42,
            legacy_username="heneks",
        )

        # 1 active conductor
        result["dirigent"] = upsert_member(
            "dirigent@lkss.test",
            first_name="Astrid",
            last_name="Nyström",
            membership_status=MembershipStatus.ACTIVE,
            voice_part=VoicePart.DIR,
            is_staff=True,
            musicum_card_type=MusicumCardType.CHOIR_ISSUED,
            musicum_card_number="LKSS-001",
            start_term="2022h",
            notable_skills="Körledning, arrangering",
        )

        # 32 active singers (8 per voice part, reusing webbmaster in T2 & sangare in T1)
        part_targets = {
            VoicePart.T1: 7,
            VoicePart.T2: 7,
            VoicePart.B1: 8,
            VoicePart.B2: 8,
        }
        all_active: list[Member] = [result["webbmaster"], result["sangare"]]
        binder = 103
        for part, count in part_targets.items():
            for idx in range(count):
                first = fake.first_name_male()
                last = fake.last_name()
                card_type = (
                    MusicumCardType.CHOIR_ISSUED
                    if idx == 0
                    else (MusicumCardType.PERSONAL if idx % 3 == 0 else MusicumCardType.NONE)
                )
                card_num = f"LKSS-{binder}" if card_type == MusicumCardType.CHOIR_ISSUED else ""
                m = upsert_member(
                    f"{part.lower()}.{idx + 1}@lkss.test",
                    first_name=first,
                    last_name=last,
                    membership_status=MembershipStatus.ACTIVE,
                    voice_part=part,
                    musicum_card_type=card_type,
                    musicum_card_number=card_num,
                    start_term=rng.choice(["2022h", "2023h", "2024h", "2025h", "2026v"]),
                    binder_number=binder,
                    wont_eat=rng.choice(["", "", "", "Vegetariskt", "Laktosfritt"]),
                )
                all_active.append(m)
                binder += 1
        result["active_list"] = all_active  # type: ignore[assignment]

        # 4 ON_LEAVE singers
        leave_parts = [VoicePart.T1, VoicePart.T2, VoicePart.B1, VoicePart.B2]
        for idx, part in enumerate(leave_parts, start=1):
            upsert_member(
                f"tjanstledig.{idx}@lkss.test",
                first_name=fake.first_name_male(),
                last_name=fake.last_name(),
                membership_status=MembershipStatus.ON_LEAVE,
                voice_part=part,
                start_term="2023v",
            )

        # 7 additional ALUMNUS members (1 opted out of Fracktuellt)
        for idx in range(1, 8):
            upsert_member(
                f"gamling.{idx}@lkss.test",
                first_name=fake.first_name_male(),
                last_name=fake.last_name(),
                membership_status=MembershipStatus.ALUMNUS,
                voice_part=rng.choice([VoicePart.T1, VoicePart.T2, VoicePart.B1, VoicePart.B2]),
                receives_fracktuellt=(idx != 7),
                start_term=f"{rng.randint(2005, 2019)}h",
            )

        # 2 HONORARY members
        for idx in range(1, 3):
            upsert_member(
                f"heders.{idx}@lkss.test",
                first_name=fake.first_name(),
                last_name=fake.last_name(),
                membership_status=MembershipStatus.HONORARY,
                start_term="1998h",
            )

        # 2 deceased members (orthogonal deceased_date, preserving HONORARY / ALUMNUS status)
        upsert_member(
            None,
            first_name="Gösta",
            last_name="Söderberg",
            membership_status=MembershipStatus.HONORARY,
            voice_part=VoicePart.B2,
            deceased_date=date(2021, 5, 14),
            start_term="1978h",
        )
        upsert_member(
            None,
            first_name="Lennart",
            last_name="Holm",
            membership_status=MembershipStatus.ALUMNUS,
            voice_part=VoicePart.T2,
            deceased_date=date(2023, 11, 2),
            start_term="1992h",
        )

        return result

    def _seed_roles(self) -> dict[str, Role]:
        roles: dict[str, Role] = {}
        for slug, name, category, email, sort_order in ROLES_SPEC:
            role, _ = Role.objects.get_or_create(
                slug=slug,
                defaults={
                    "name": name,
                    "category": category,
                    "email_address": email,
                    "sort_order": sort_order,
                },
            )
            roles[slug] = role
        return roles

    def _seed_groups(self, members_by_key: dict[str, Any]) -> dict[str, Group]:
        groups: dict[str, Group] = {}

        for slug, name, rule, email, aliases, show_matrikel, order in SYSTEM_GROUPS_SPEC:
            group, _ = Group.objects.get_or_create(
                slug=slug,
                defaults={
                    "name": name,
                    "kind": GroupKind.DERIVED,
                    "system_rule": rule,
                    "email_address": email,
                    "email_aliases": aliases,
                    "show_in_matrikel": show_matrikel,
                    "sort_order": order,
                },
            )
            groups[slug] = group

        for slug, name, email, show_matrikel, order, role_slugs, group_slugs in DERIVED_GROUPS_SPEC:
            group, _ = Group.objects.get_or_create(
                slug=slug,
                defaults={
                    "name": name,
                    "kind": GroupKind.DERIVED,
                    "email_address": email,
                    "show_in_matrikel": show_matrikel,
                    "sort_order": order,
                },
            )
            group.included_roles.set(Role.objects.filter(slug__in=role_slugs))
            group.included_groups.set(Group.objects.filter(slug__in=group_slugs))
            groups[slug] = group

        # Manual groups
        vsop, _ = Group.objects.get_or_create(
            slug="vsop",
            defaults={
                "name": "V.S.O.P.",
                "kind": GroupKind.MANUAL,
                "email_address": "vsop@lkss.test",
                "show_in_matrikel": True,
                "sort_order": 55,
            },
        )
        GroupMembership.objects.get_or_create(group=vsop, member=members_by_key["gamling"])
        groups["vsop"] = vsop

        noviser, _ = Group.objects.get_or_create(
            slug="noviser",
            defaults={
                "name": "Noviser",
                "kind": GroupKind.MANUAL,
                "show_in_matrikel": True,
                "sort_order": 56,
            },
        )
        GroupMembership.objects.get_or_create(group=noviser, member=members_by_key["sangare"])
        groups["noviser"] = noviser

        # Tours
        active_list: list[Member] = members_by_key["active_list"]
        for slug, name, year in [
            ("island-2016", "Island 2016", 2016),
            ("wales-2019", "Wales 2019", 2019),
            ("nsss-2020", "NSSS2020", 2020),
        ]:
            tour, _ = Group.objects.get_or_create(
                slug=slug,
                defaults={"name": name, "kind": GroupKind.TOUR, "year": year, "sort_order": 200},
            )
            GroupMembership.objects.get_or_create(group=tour, member=members_by_key["gamling"])
            GroupMembership.objects.get_or_create(group=tour, member=members_by_key["webbmaster"])
            groups[slug] = tour

        # Contract choir
        avtal1, _ = Group.objects.get_or_create(
            slug="avtalskor-1",
            defaults={
                "name": "Avtalskör 1",
                "kind": GroupKind.CONTRACT_CHOIR,
                "email_address": "avtal1@lkss.test",
                "sort_order": 150,
            },
        )
        for member in active_list[:10]:
            GroupMembership.objects.get_or_create(group=avtal1, member=member)
        groups["avtalskor-1"] = avtal1

        return groups

    def _seed_role_assignments(
        self,
        members_by_key: dict[str, Any],
        roles: dict[str, Role],
    ) -> None:
        active_list: list[Member] = members_by_key["active_list"]
        current_year_start = date(2026, 1, 1)

        # Current assignments
        assignments = [
            (members_by_key["webbmaster"], roles["webbmastare"], current_year_start, None),
            (members_by_key["dirigent"], roles["dirigent"], date(2022, 9, 1), None),
            (active_list[2], roles["ordforande-styrelse"], current_year_start, None),
            (active_list[3], roles["ordforande-vice"], current_year_start, None),
            (active_list[4], roles["sekreterare"], current_year_start, None),
            (active_list[5], roles["kassor"], current_year_start, None),
            (active_list[6], roles["styrelseledamot"], current_year_start, None),
            (active_list[7], roles["klubbmastare"], current_year_start, None),
            (active_list[8], roles["notbibliotekarie"], current_year_start, None),
            (active_list[9], roles["informationschef"], current_year_start, None),
            (active_list[10], roles["personalintendent"], current_year_start, None),
            (active_list[11], roles["stamledare-t1"], current_year_start, None),
            (active_list[12], roles["stamledare-t2"], current_year_start, None),
            (active_list[13], roles["stamledare-b1"], current_year_start, None),
            (active_list[14], roles["stamledare-b2"], current_year_start, None),
        ]
        # Historical assignments
        assignments.extend(
            [
                (
                    members_by_key["gamling"],
                    roles["ordforande-styrelse"],
                    date(2017, 1, 1),
                    date(2018, 12, 31),
                ),
                (
                    members_by_key["webbmaster"],
                    roles["webbgruppsmedlem"],
                    date(2024, 1, 1),
                    date(2025, 12, 31),
                ),
            ]
        )

        for member, role, start, end in assignments:
            RoleAssignment.objects.get_or_create(
                member=member,
                role=role,
                start_date=start,
                end_date=end,
            )

    def _seed_events_and_reglists(
        self,
        members_by_key: dict[str, Any],
        groups: dict[str, Group],
        rng: random.Random,
    ) -> None:
        event_types: dict[str, EventType] = {}
        for slug, name, color in [
            ("rep", "Rep", "indigo"),
            ("konsert", "Konsert", "amber"),
            ("alumnevent", "Alumnevent", "emerald"),
            ("ovrigt", "Övrigt", "slate"),
        ]:
            et, _ = EventType.objects.get_or_create(
                slug=slug,
                defaults={"name": name, "color": color},
            )
            event_types[slug] = et

        now = timezone.now().replace(minute=0, second=0, microsecond=0)
        events_spec = [
            (
                "Tisdagsrep — Vårrepertoar",
                "rep",
                now - timedelta(days=7),
                2,
                "Musicum, Linköping",
                EventVisibility.ALL_MEMBERS,
                [],
                True,
            ),
            (
                "Tisdagsrep — Stämrep",
                "rep",
                now + timedelta(days=3),
                2,
                "Musicum, Linköping",
                EventVisibility.ALL_MEMBERS,
                [],
                True,
            ),
            (
                "Vårkonsert i Domkyrkan",
                "konsert",
                now + timedelta(days=21),
                3,
                "Linköpings domkyrka",
                EventVisibility.ALL_MEMBERS,
                [],
                True,
            ),
            (
                "Styrelsemöte #4",
                "ovrigt",
                now + timedelta(days=5),
                2,
                "Musicum, Konferensrummet",
                EventVisibility.GROUPS,
                ["styrelse"],
                False,
            ),
            (
                "Alumnpub & Gamlingsträff",
                "alumnevent",
                now + timedelta(days=30),
                4,
                "VilleValla Pub",
                EventVisibility.ALL_MEMBERS,
                [],
                True,
            ),
        ]

        active_list: list[Member] = members_by_key["active_list"]
        statuses = [
            RegistrationStatus.YES,
            RegistrationStatus.YES,
            RegistrationStatus.NO,
            RegistrationStatus.MAYBE,
        ]

        for (
            title,
            type_slug,
            start_at,
            hours,
            location,
            vis,
            target_slugs,
            with_reglist,
        ) in events_spec:
            event, _ = Event.objects.get_or_create(
                title=title,
                start_at=start_at,
                defaults={
                    "event_type": event_types[type_slug],
                    "end_at": start_at + timedelta(hours=hours),
                    "location": location,
                    "visibility": vis,
                    "created_by": members_by_key["webbmaster"],
                },
            )
            if target_slugs:
                event.audience_groups.set(Group.objects.filter(slug__in=target_slugs))

            if with_reglist:
                reglist, _ = Reglist.objects.get_or_create(
                    event=event,
                    name=f"Anmälan: {title}",
                    defaults={
                        "deadline": start_at - timedelta(days=1),
                        "admin_group": groups["anmalningslisteadm"],
                    },
                )
                ReglistTargetGroup.objects.get_or_create(
                    reglist=reglist,
                    group=groups["koren"],
                    defaults={"expected": True},
                )
                for member in active_list[:12]:
                    status = rng.choice(statuses)
                    Registration.objects.get_or_create(
                        reglist=reglist,
                        member=member,
                        defaults={
                            "status": status,
                            "comment": (
                                "Kan bli sen 10 min" if status == RegistrationStatus.MAYBE else ""
                            ),
                        },
                    )
