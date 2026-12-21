from __future__ import annotations

import io
import os
import random
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from faker import Faker
from PIL import Image, ImageDraw, ImageFont, UnidentifiedImageError

from events.models import (
    Announcement,
    Event,
    EventSlot,
    EventType,
    EventVisibility,
    Registration,
    RegistrationStatus,
    Reglist,
    ReglistTargetGroup,
    SignupMode,
)
from events.services import snapshot_reglist_invitees
from gallery.models import Photo, PhotoAlbum
from groups.models import (
    Group,
    GroupKind,
    GroupMembership,
    Role,
    RoleAssignment,
)
from members.models import (
    ContactMethod,
    Member,
    MembershipStatus,
    MusicumCardType,
    VoicePart,
)
from migration.management.commands.seed_dev import (
    DERIVED_GROUPS_SPEC,
    DEV_PASSWORD,
    ROLES_SPEC,
    SYSTEM_GROUPS_SPEC,
)

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}

LINKOPING_STREETS = [
    "Storgatan 42",
    "Rydsvägen 112",
    "Kaserngatan 18",
    "Kungsgatan 27",
    "Djurgårdsgatan 64",
    "Platensgatan 15",
    "Nygatan 33",
    "Klostergatan 9",
    "Ågatan 51",
    "S:t Larsgatan 22",
    "Björnkärrsgatan 8",
    "Valla Allé 14",
]

ALUMNI_CITIES = [
    ("113 46 Stockholm", "Sveavägen 88"),
    ("412 58 Göteborg", "Gibraltargatan 24"),
    ("752 36 Uppsala", "Kyrkogårdsgatan 19"),
    ("223 50 Lund", "Södra Esplanaden 11"),
    ("602 24 Norrköping", "Drottninggatan 41"),
]

NICKNAMES = [
    "Pelle",
    "Mackan",
    "Jonte",
    "Kalle",
    "Loffe",
    "Gurra",
    "Bengan",
    "Nisse",
    "Sillen",
    "Kotte",
    "Basse",
    "Toffe",
    "Mange",
    "Stickan",
    "Fille",
    "Bagarn",
]

BIOS_ACTIVE = [
    "Läser teknisk fysik på LiU och sjunger helst allt som går i högt tempo.",
    "Civilingenjörsstudent i datateknik. Gillar stämrep, kaffe och sena eftersittningar.",
    "Doktorand i akustik som älskar manskörsklang och klassiska serenader.",
    "Maskinteknikstudent med bakgrund i brassband och kyrkokör.",
    "Pluggar medicin och tar hand om stämkompisarna med både noter och halstabletter.",
    "Designstudent på Campus Norrköping som pendlar till Musicum varje tisdag.",
    "Industriell ekonomi-student med svaghet för bellmanvisor och frackmiddagar.",
    "Nyinflyttad till Linköping som hittade hem direkt i manskören.",
]

SKILLS_POOL = [
    "",
    "",
    "Gitarr, arrangering",
    "Piano, gehörsträning",
    "Ljudteknik, inspelning",
    "Grafisk design, foto",
    "Projektledning, ekonomi",
    "Körledning, notläsning",
]

RSVP_COMMENTS_YES = [
    "",
    "",
    "",
    "Tar med extra notpärm.",
    "Kommer direkt från labb.",
    "Kan hjälpa till att rigga stolar.",
    "Taggar!",
]

RSVP_COMMENTS_MAYBE = [
    "Kan bli 10 min sen efter föreläsning.",
    "Inväntar besked om tenta.",
    "Osäker på tågtiden, återkommer senast dagen innan.",
]

RSVP_COMMENTS_NO = [
    "",
    "Bortrest över helgen.",
    "Tenta samma kväll.",
    "Hängig i halsen, vill inte smitta stämman.",
    "Familjemiddag.",
]


def _load_font(size: int) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _collect_local_images(directory: Path) -> list[Path]:
    if not directory.exists() or not directory.is_dir():
        return []
    valid: list[Path] = []
    for path in sorted(directory.iterdir()):
        if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS:
            try:
                with Image.open(path) as img:
                    img.verify()
                valid.append(path)
            except UnidentifiedImageError, OSError:
                continue
    return valid


class Command(BaseCommand):
    help = "Seed a realistic full-semester synthetic dataset ('serious mock') for VPS feedback."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Delete existing domain data before seeding.",
        )
        parser.add_argument(
            "--confirm-demo",
            action="store_true",
            help="Required when DEBUG=False to confirm seeding synthetic demo data.",
        )
        parser.add_argument(
            "--password",
            default="",
            help="Shared password for seeded accounts (or SEED_PASSWORD / DEMO_LOGIN_PASSWORD).",
        )
        parser.add_argument(
            "--photos-dir",
            default="",
            help="Optional local directory with portraits/ and/or albums/ images to import.",
        )

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        if not settings.DEBUG and not options["confirm_demo"]:
            raise CommandError("seed_demo kräver --confirm-demo när DEBUG=False.")

        raw_password = (
            options["password"].strip()
            or os.environ.get("SEED_PASSWORD", "").strip()
            or os.environ.get("DEMO_LOGIN_PASSWORD", "").strip()
        )
        if not raw_password:
            if settings.DEBUG:
                raw_password = DEV_PASSWORD
            else:
                raise CommandError(
                    "Ange --password (eller miljövariabeln SEED_PASSWORD / DEMO_LOGIN_PASSWORD) "
                    "när DEBUG=False."
                )

        if options["reset"]:
            self.stdout.write("Rensar befintlig data inför seriös demoseed...")
            Photo.objects.all().delete()
            PhotoAlbum.objects.all().delete()
            EventSlot.objects.all().delete()
            Announcement.objects.all().delete()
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
        Faker.seed(202704)
        rng = random.Random(202704)
        hashed_password = make_password(raw_password)

        members_by_key = self._seed_members(fake, rng, hashed_password)
        roles = self._seed_roles()
        groups = self._seed_groups(members_by_key)
        self._seed_role_assignments(members_by_key, roles)
        self._seed_events_and_announcements(members_by_key, groups, rng)
        self._seed_gallery_and_portraits(
            members_by_key,
            groups,
            photos_dir=options["photos_dir"].strip(),
        )

        self.stdout.write(self.style.SUCCESS("Seriös demodata skapad!"))
        self.stdout.write(f"  Medlemmar: {Member.objects.count()} st")
        self.stdout.write(f"  Händelser: {Event.objects.count()} st")
        self.stdout.write(
            f"  Fotoalbum: {PhotoAlbum.objects.count()} st ({Photo.objects.count()} bilder)"
        )
        self.stdout.write("  Inloggningskonton (samma lösenord som --password):")
        self.stdout.write("    - webbmaster@lkss.test (Webbmästare / Superadmin, T2)")
        self.stdout.write("    - sangare@lkss.test (Aktiv sångare, T1)")
        self.stdout.write("    - gamling@lkss.test (Gamling / Alumn, B1)")

    def _seed_members(
        self,
        fake: Faker,
        rng: random.Random,
        hashed_password: str,
    ) -> dict[str, Any]:
        result: dict[str, Any] = {}

        def upsert_member(
            email: str | None,
            *,
            first_name: str,
            last_name: str,
            membership_status: str,
            voice_part: str = "",
            nickname: str = "",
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
            bio: str = "",
            company: str = "",
            address_line1: str = "",
            postal_address: str = "582 22 Linköping",
            legacy_username: str = "",
        ) -> Member:
            defaults: dict[str, Any] = {
                "first_name": first_name,
                "last_name": last_name,
                "nickname": nickname,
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
                "address_line1": address_line1 or rng.choice(LINKOPING_STREETS),
                "postal_address": postal_address,
                "country": "Sverige",
                "company": company,
                "wont_eat": wont_eat,
                "notable_skills": notable_skills,
                "bio": bio,
                "legacy_username": legacy_username,
                "password": hashed_password if email else "!",
                "contact_method": ContactMethod.NONE if deceased_date else ContactMethod.EMAIL,
            }
            if email:
                member, created = Member.objects.get_or_create(email=email, defaults=defaults)
                if created:
                    member.password = hashed_password
                    member.save(update_fields=["password"])
            else:
                member, _ = Member.objects.get_or_create(
                    first_name=first_name,
                    last_name=last_name,
                    deceased_date=deceased_date,
                    defaults={**defaults, "email": None},
                )
            return member

        # 3 predictable feedback accounts
        result["webbmaster"] = upsert_member(
            "webbmaster@lkss.test",
            first_name="Freja",
            last_name="Lindström",
            nickname="Frey",
            membership_status=MembershipStatus.ACTIVE,
            voice_part=VoicePart.T2,
            is_staff=True,
            is_superuser=True,
            musicum_card_type=MusicumCardType.CHOIR_ISSUED,
            musicum_card_number="LKSS-101",
            start_term="2023h",
            binder_number=101,
            notable_skills="Django, React, ljudteknik",
            bio="Webbmästare för internwebben och ständigt redo med stämtonen i T2.",
            company="Linköpings universitet",
            address_line1="Storgatan 42",
            legacy_username="freli01",
        )
        result["sangare"] = upsert_member(
            "sangare@lkss.test",
            first_name="Oskar",
            last_name="Bergström",
            nickname="Osse",
            membership_status=MembershipStatus.ACTIVE,
            voice_part=VoicePart.T1,
            musicum_card_type=MusicumCardType.PERSONAL,
            start_term="2025h",
            binder_number=102,
            wont_eat="Nötter",
            notable_skills="Gitarr, sånghäften",
            bio="Förstatenor från 25h. Missar ogärna en Nolle-P-sjungning eller vårsittning.",
            company="LiU — Datateknik",
            address_line1="Rydsvägen 112",
            legacy_username="oskbe02",
        )
        result["gamling"] = upsert_member(
            "gamling@lkss.test",
            first_name="Henrik",
            last_name="Ekström",
            nickname="Henke",
            membership_status=MembershipStatus.ALUMNUS,
            voice_part=VoicePart.B1,
            start_term="2014h",
            binder_number=42,
            bio="F.d. ordförande (2017–2018). Numera i Stockholm men dyker upp på jubileer.",
            company="Saab AB",
            address_line1="Sveavägen 88",
            postal_address="113 46 Stockholm",
            legacy_username="heneks",
        )

        # Conductor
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
            notable_skills="Körledning, arrangering, piano",
            bio="Körens dirigent och konstnärliga ledare sedan hösten 2022.",
            company="Musiklinjen / Frilans",
        )

        # 48 active singers total (12 per voice part: 12 T1, 12 T2, 12 B1, 12 B2)
        part_targets = {
            VoicePart.T1: 11,  # + sangare = 12
            VoicePart.T2: 11,  # + webbmaster = 12
            VoicePart.B1: 12,
            VoicePart.B2: 12,
        }
        all_active: list[Member] = [result["webbmaster"], result["sangare"]]
        binder = 103
        for part, count in part_targets.items():
            for idx in range(count):
                first = fake.first_name_male()
                last = fake.last_name()
                card_type = (
                    MusicumCardType.CHOIR_ISSUED
                    if idx < 2
                    else (MusicumCardType.PERSONAL if idx % 3 == 0 else MusicumCardType.NONE)
                )
                card_num = f"LKSS-{binder}" if card_type == MusicumCardType.CHOIR_ISSUED else ""
                m = upsert_member(
                    f"{part.lower()}.{idx + 1}@lkss.test",
                    first_name=first,
                    last_name=last,
                    nickname=rng.choice(NICKNAMES) if rng.random() < 0.45 else "",
                    membership_status=MembershipStatus.ACTIVE,
                    voice_part=part,
                    musicum_card_type=card_type,
                    musicum_card_number=card_num,
                    start_term=rng.choice(
                        ["2020h", "2021h", "2022h", "2023h", "2024h", "2025h", "2026v"]
                    ),
                    binder_number=binder,
                    wont_eat=rng.choice(
                        ["", "", "", "", "Vegetariskt", "Laktosfritt", "Glutenfritt"]
                    ),
                    notable_skills=rng.choice(SKILLS_POOL),
                    bio=rng.choice(BIOS_ACTIVE),
                    company=rng.choice(
                        ["Linköpings universitet", "LiU — Teknisk fysik", "LiU — Medicin", ""]
                    ),
                )
                all_active.append(m)
                binder += 1
        result["active_list"] = all_active

        # 5 ON_LEAVE (Tjänstlediga)
        leave_list: list[Member] = []
        for idx, part in enumerate(
            [VoicePart.T1, VoicePart.T2, VoicePart.B1, VoicePart.B2, VoicePart.T1], start=1
        ):
            leave_list.append(
                upsert_member(
                    f"tjanstledig.{idx}@lkss.test",
                    first_name=fake.first_name_male(),
                    last_name=fake.last_name(),
                    membership_status=MembershipStatus.ON_LEAVE,
                    voice_part=part,
                    start_term="2023v",
                    bio="Tjänstledig denna termin för utbytesstudier / exjobb.",
                )
            )
        result["leave_list"] = leave_list

        # 13 additional ALUMNUS (14 total with gamling)
        alumni_list: list[Member] = [result["gamling"]]
        for idx in range(1, 14):
            postal, street = ALUMNI_CITIES[idx % len(ALUMNI_CITIES)]
            alumni_list.append(
                upsert_member(
                    f"gamling.{idx}@lkss.test",
                    first_name=fake.first_name_male(),
                    last_name=fake.last_name(),
                    nickname=rng.choice(NICKNAMES) if idx % 3 == 0 else "",
                    membership_status=MembershipStatus.ALUMNUS,
                    voice_part=rng.choice([VoicePart.T1, VoicePart.T2, VoicePart.B1, VoicePart.B2]),
                    receives_fracktuellt=(idx not in {11, 13}),
                    start_term=f"{rng.randint(2004, 2020)}h",
                    address_line1=street,
                    postal_address=postal,
                    company=rng.choice(["Ericsson", "Spotify", "Sweco", "Region Östergötland", ""]),
                    bio="Tidigare aktiv sångare i LKSS, alltid redo för jubileumskonsert.",
                )
            )
        result["alumni_list"] = alumni_list

        # 3 living HONORARY
        honorary_list: list[Member] = []
        for idx in range(1, 4):
            honorary_list.append(
                upsert_member(
                    f"heders.{idx}@lkss.test",
                    first_name=fake.first_name(),
                    last_name=fake.last_name(),
                    membership_status=MembershipStatus.HONORARY,
                    voice_part=rng.choice([VoicePart.T2, VoicePart.B1, VoicePart.B2]),
                    start_term=f"{1985 + idx * 4}h",
                    bio="Hedersmedlem för mångåriga insatser för Linköpings Studentsångare.",
                )
            )
        result["honorary_list"] = honorary_list

        # 3 deceased (orthogonal deceased_date)
        for first, last, status, part, d_date, term in [
            (
                "Gösta",
                "Söderberg",
                MembershipStatus.HONORARY,
                VoicePart.B2,
                date(2021, 5, 14),
                "1978h",
            ),
            ("Lennart", "Holm", MembershipStatus.ALUMNUS, VoicePart.T2, date(2023, 11, 2), "1992h"),
            (
                "Sven-Erik",
                "Nyström",
                MembershipStatus.ALUMNUS,
                VoicePart.B1,
                date(2019, 3, 21),
                "1986h",
            ),
        ]:
            upsert_member(
                None,
                first_name=first,
                last_name=last,
                membership_status=status,
                voice_part=part,
                deceased_date=d_date,
                start_term=term,
                receives_fracktuellt=False,
            )

        return result

    def _seed_roles(self) -> dict[str, Role]:
        roles: dict[str, Role] = {}
        for (
            slug,
            name,
            short_code,
            category,
            organ,
            expected_seats,
            vu_contact,
            email,
            sort_order,
            description,
        ) in ROLES_SPEC:
            role, _ = Role.objects.update_or_create(
                slug=slug,
                defaults={
                    "name": name,
                    "short_code": short_code,
                    "category": category,
                    "primary_organ": organ,
                    "expected_seats": expected_seats,
                    "is_active_role": True,
                    "vu_contact": vu_contact,
                    "email_address": email,
                    "sort_order": sort_order,
                    "description": description,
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

        active_list: list[Member] = members_by_key["active_list"]
        alumni_list: list[Member] = members_by_key["alumni_list"]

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
        for m in alumni_list[:5]:
            GroupMembership.objects.get_or_create(group=vsop, member=m)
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
        for m in active_list[38:44]:
            GroupMembership.objects.get_or_create(group=noviser, member=m)
        groups["noviser"] = noviser

        # 5 Tours
        tours_spec = [
            (
                "island-2016",
                "Island 2016",
                2016,
                200,
                alumni_list[:8] + [members_by_key["webbmaster"]],
            ),
            (
                "wales-2019",
                "Wales 2019",
                2019,
                201,
                alumni_list[:10] + [members_by_key["webbmaster"]],
            ),
            ("nsss-2020", "NSSS2020", 2020, 202, alumni_list[:6] + active_list[:8]),
            ("tallinn-2024", "Tallinn 2024", 2024, 203, active_list[:18] + alumni_list[:4]),
            ("uppsala-2027", "Uppsalaturné 2027", 2027, 205, active_list[:20]),
        ]
        for slug, name, year, order, tour_members in tours_spec:
            tour, _ = Group.objects.get_or_create(
                slug=slug,
                defaults={"name": name, "kind": GroupKind.TOUR, "year": year, "sort_order": order},
            )
            for m in tour_members:
                GroupMembership.objects.get_or_create(group=tour, member=m)
            groups[slug] = tour

        # 3 Contract choirs (12 active singers each: 3 per voice part)
        by_part: dict[str, list[Member]] = {
            VoicePart.T1: [m for m in active_list if m.voice_part == VoicePart.T1],
            VoicePart.T2: [m for m in active_list if m.voice_part == VoicePart.T2],
            VoicePart.B1: [m for m in active_list if m.voice_part == VoicePart.B1],
            VoicePart.B2: [m for m in active_list if m.voice_part == VoicePart.B2],
        }
        for c_idx in range(1, 4):
            slug = f"avtalskor-{c_idx}"
            avtal, _ = Group.objects.get_or_create(
                slug=slug,
                defaults={
                    "name": f"Avtalskör {c_idx}",
                    "kind": GroupKind.CONTRACT_CHOIR,
                    "email_address": f"avtal{c_idx}@lkss.test",
                    "sort_order": 150 + c_idx,
                },
            )
            offset = (c_idx - 1) * 3
            for part in (VoicePart.T1, VoicePart.T2, VoicePart.B1, VoicePart.B2):
                for m in by_part[part][offset : offset + 3]:
                    GroupMembership.objects.get_or_create(group=avtal, member=m)
            groups[slug] = avtal

        return groups

    def _seed_role_assignments(
        self,
        members_by_key: dict[str, Any],
        roles: dict[str, Role],
    ) -> None:
        active_list: list[Member] = members_by_key["active_list"]
        alumni_list: list[Member] = members_by_key["alumni_list"]
        start_2026 = date(2026, 1, 1)

        # Current assignments (leaving 5 standing seats intentionally vacant for /poster/)
        assignments: list[tuple[Member, Role, date, date | None]] = [
            (members_by_key["webbmaster"], roles["webbmastare"], start_2026, None),
            (members_by_key["dirigent"], roles["dirigent"], date(2022, 9, 1), None),
            (active_list[2], roles["ordforande"], start_2026, None),
            (active_list[3], roles["vice-ordforande"], start_2026, None),
            (active_list[4], roles["sekreterare"], start_2026, None),
            (active_list[5], roles["kassor"], start_2026, None),
            (active_list[6], roles["styrelseledamot"], start_2026, None),  # 1 of 2 filled
            (active_list[7], roles["andre-vice-ordforande"], start_2026, None),
            (active_list[8], roles["bokningsansvarig"], start_2026, None),
            (active_list[9], roles["klubbmastare"], start_2026, None),
            (active_list[10], roles["informationschef"], start_2026, None),
            (active_list[11], roles["musikutskottets-ordforande"], start_2026, None),
            (active_list[12], roles["vice-dirigent"], start_2026, None),
            (active_list[13], roles["stamledare-t1"], start_2026, None),
            (active_list[14], roles["stamledare-t2"], start_2026, None),
            (active_list[15], roles["stamledare-b1"], start_2026, None),
            (active_list[16], roles["stamledare-b2"], start_2026, None),
            (active_list[17], roles["notbibliotekarie"], start_2026, None),
            (active_list[18], roles["vice-notbibliotekarie"], start_2026, None),
            (active_list[19], roles["andre-vice-dirigent"], start_2026, None),
            (active_list[20], roles["redaktor"], start_2026, None),
            (active_list[21], roles["grafiskt-ansvarig"], start_2026, None),
            (active_list[22], roles["biljettforman"], start_2026, None),
            (active_list[23], roles["intendent"], start_2026, None),
            (active_list[24], roles["kaffepetter"], start_2026, None),
            (active_list[25], roles["snapshane"], start_2026, None),
            (active_list[26], roles["webbgruppsmedlem"], start_2026, None),
            (active_list[27], roles["sponsgruppsmedlem"], start_2026, None),
            (active_list[28], roles["arkivarie"], start_2026, None),
            (active_list[29], roles["ceremonimastare"], start_2026, None),
            (active_list[30], roles["ljudtekniker"], start_2026, None),
            (active_list[31], roles["personalintendent"], start_2026, None),
            (active_list[32], roles["avtalskorsansvarig"], start_2026, None),
            (active_list[33], roles["aggerare"], start_2026, None),
            (active_list[34], roles["sammankallande-valberedning"], start_2026, None),
            (active_list[35], roles["valberedningsledamot"], start_2026, None),  # 1 of 2 filled
            (active_list[36], roles["revisor"], start_2026, None),
            (active_list[37], roles["revisor"], start_2026, None),
            # Intentionally vacant: styrelseledamot (2nd seat), vice-kassor, koreograf,
            # kronikor, valberedningsledamot (2nd seat)
        ]

        # Historical assignments for alumni & senior singers
        assignments.extend(
            [
                (
                    members_by_key["gamling"],
                    roles["ordforande"],
                    date(2017, 1, 1),
                    date(2018, 12, 31),
                ),
                (
                    members_by_key["webbmaster"],
                    roles["webbgruppsmedlem"],
                    date(2024, 1, 1),
                    date(2025, 12, 31),
                ),
                (alumni_list[1], roles["klubbmastare"], date(2019, 1, 1), date(2020, 12, 31)),
                (alumni_list[2], roles["kassor"], date(2020, 1, 1), date(2021, 12, 31)),
                (alumni_list[3], roles["vice-ordforande"], date(2021, 1, 1), date(2022, 12, 31)),
                (alumni_list[4], roles["notbibliotekarie"], date(2022, 1, 1), date(2023, 12, 31)),
                (active_list[3], roles["stamledare-t2"], date(2024, 1, 1), date(2025, 12, 31)),
                (active_list[5], roles["vice-kassor"], date(2025, 1, 1), date(2025, 12, 31)),
            ]
        )

        for member, role, start, end in assignments:
            RoleAssignment.objects.get_or_create(
                member=member,
                role=role,
                start_date=start,
                end_date=end,
            )

    def _seed_events_and_announcements(
        self,
        members_by_key: dict[str, Any],
        groups: dict[str, Group],
        rng: random.Random,
    ) -> None:
        event_types: dict[str, EventType] = {}
        for slug, name, color in [
            ("rep", "Rep", "indigo"),
            ("sjungning", "Sjungning", "amber"),
            ("fest", "Fest", "rose"),
            ("resa", "Resa", "emerald"),
            ("ovrigt", "Övrigt", "slate"),
        ]:
            et, _ = EventType.objects.update_or_create(
                slug=slug,
                defaults={"name": name, "color": color},
            )
            event_types[slug] = et

        now = timezone.now().replace(minute=0, second=0, microsecond=0)

        # 7 Bulletin-board announcements with staggered timestamps
        announcements_spec = [
            (
                "Vårterminens repertoar & stämrep",
                "Alla noter till vårkonserten i Domkyrkan finns nu utdelade i Musicum. "
                "Glöm inte att svara på anmälningslistorna inför kommande rep och kolla "
                "stämfilerna innan tisdag!",
                True,
                members_by_key["dirigent"],
                2,
            ),
            (
                "Nolle-P-sjungningar öppna för anmälan",
                "Fem nya sjungningar under mottagningen ligger nu ute i Kalendariet med "
                "öppna stämplatser. Hoppa in på din stämma och hjälp oss visa upp LKSS!",
                True,
                members_by_key["webbmaster"],
                4,
            ),
            (
                "Gemensam vårfest med Linnea — anmälan via Google Forms",
                "Vi kör en gemensam vårfest på Nationernas Hus ihop med Linnea! Anmälan, "
                "specialkost och dryckesval görs i det delade Google-formuläret som ligger "
                "länkat direkt på händelsen i Kalendariet.",
                False,
                members_by_key["active_list"][9],
                7,
            ),
            (
                "Frackprovning & medaljgenomgång nästa tisdag",
                "Ceremonimästaren finns på plats i Musicum från 17:30 före repet för nya "
                "sångare som behöver prova frack eller få hjälp med ordnar inför konserten.",
                False,
                members_by_key["active_list"][29],
                11,
            ),
            (
                "Uppsalaturné 2027 — tågtider & packlista",
                "Preliminär avresa från Linköping C fredag 15:10. Ta med svart notpärm, "
                "komplett frackutrustning och studentmössa.",
                False,
                members_by_key["active_list"][3],
                16,
            ),
            (
                "Lämna förslag till Valberedningen",
                "Inför vårmötet tar valberedningen tacksamt emot nomineringar till vakanta "
                "poster i styrelse, utskott och funktionärskår.",
                False,
                members_by_key["active_list"][34],
                22,
            ),
            (
                "Prenumerera på körens kalender (.ics)",
                "På Kalendarium-sidan hittar du din personliga .ics-länk som uppdateras "
                "automatiskt i Google Calendar, Apple Calendar och Outlook.",
                False,
                members_by_key["webbmaster"],
                30,
            ),
        ]
        for title, body, pinned, author, days_ago in announcements_spec:
            post, created = Announcement.objects.get_or_create(
                title=title,
                defaults={"body": body, "is_pinned": pinned, "author": author},
            )
            if created:
                Announcement.objects.filter(pk=post.pk).update(
                    created_at=now - timedelta(days=days_ago)
                )

        active_list: list[Member] = members_by_key["active_list"]
        keep_pending_ids = {members_by_key["sangare"].pk, members_by_key["webbmaster"].pk}
        uppsala_tour = groups["uppsala-2027"]

        # Full-semester RSVP & restricted-visibility events (past + upcoming)
        rsvp_events_spec: list[tuple[Any, ...]] = [
            # Past events
            (
                "Terminsstart & Stämrep",
                "rep",
                now - timedelta(days=49),
                2,
                "Musicum, Linköping",
                EventVisibility.ALL_MEMBERS,
                [],
                True,
                None,
                "Terminsupptakt med genomgång av vårens repertoar och stämindelning.",
            ),
            (
                "Tisdagsrep — Stamrepertoar",
                "rep",
                now - timedelta(days=35),
                2,
                "Musicum, Linköping",
                EventVisibility.ALL_MEMBERS,
                [],
                True,
                None,
                "Fokus på utantillkunskap inför mottagnings- och brödsjungningar.",
            ),
            (
                "Vinterkonsert i S:t Lars kyrka",
                "sjungning",
                now - timedelta(days=28),
                3,
                "S:t Lars kyrka, Linköping",
                EventVisibility.ALL_MEMBERS,
                [],
                True,
                None,
                "Helkörskonsert i S:t Lars kyrka.\n\nSamling: 16:30 i vapenhuset.\n"
                "Klädkod: Frack med vit väst och svarta lackskor.",
            ),
            (
                "Vårmöte & Stadgeenligt årsmöte",
                "ovrigt",
                now - timedelta(days=21),
                3,
                "Musicum, Stora salen",
                EventVisibility.ALL_MEMBERS,
                [],
                True,
                None,
                "Ordinarie vårmöte med verksamhetsberättelse, ansvarsfrihet och fyllnadsval.",
            ),
            (
                "Spexsittning i Notstället",
                "fest",
                now - timedelta(days=14),
                5,
                "Notstället, Ryd",
                EventVisibility.ALL_MEMBERS,
                [],
                True,
                None,
                "Klubbmästeriets vårsupé med spex, allsång och eftersläpp i Notstället.",
            ),
            (
                "Tisdagsrep — Vårrepertoar",
                "rep",
                now - timedelta(days=7),
                2,
                "Musicum, Linköping",
                EventVisibility.ALL_MEMBERS,
                [],
                True,
                None,
                "Genomgång av vårsånger och nya arrangemang inför domkyrkokonserten.",
            ),
            # Upcoming RSVP events (7 expected for sangare/webbmaster to trigger >5 collapse)
            (
                "Tisdagsrep — Stämrep",
                "rep",
                now + timedelta(days=2),
                2,
                "Musicum, Linköping",
                EventVisibility.ALL_MEMBERS,
                [],
                True,
                None,
                "Uppdelat stämrep första timmen (T1/T2 uppe, B1/B2 nere), helkör efter fika.",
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
                None,
                "Budgetuppföljning, turnéplanering och sommarens avtalskörer.",
            ),
            (
                "Tisdagsrep — Genrep inför konsert",
                "rep",
                now + timedelta(days=9),
                2,
                "Musicum, Linköping",
                EventVisibility.ALL_MEMBERS,
                [],
                True,
                None,
                "Sista ordinarie tisdagsrepet före helkörskonserten i Domkyrkan.",
            ),
            (
                "VU-möte inför Valborg",
                "ovrigt",
                now + timedelta(days=12),
                2,
                "Musicum, Konferensrummet",
                EventVisibility.GROUPS,
                ["verkstallande-utskott"],
                False,
                None,
                "Logistik, ljudanläggning och tider inför Valborg på Borggården.",
            ),
            (
                "Extra söndagsrep — Vårkonsert",
                "rep",
                now + timedelta(days=14),
                3,
                "Musicum, Linköping",
                EventVisibility.ALL_MEMBERS,
                [],
                True,
                None,
                "Fördjupningsrep i dynamik och finslipning. Kaffepetter ordnar fika!",
            ),
            (
                "Tisdagsrep — Körklang",
                "rep",
                now + timedelta(days=16),
                2,
                "Musicum, Linköping",
                EventVisibility.ALL_MEMBERS,
                [],
                True,
                None,
                "Klangövningar och uppställning på scen.",
            ),
            (
                "Vårkonsert i Domkyrkan (Helkör)",
                "sjungning",
                now + timedelta(days=21),
                3,
                "Linköpings domkyrka",
                EventVisibility.ALL_MEMBERS,
                [],
                True,
                None,
                "Vårterminens stora helkörskonsert i Linköpings domkyrka.\n\n"
                "Samling: 16:30 i koret för akustikprov och genrep (konsertstart 18:00).\n"
                "Klädkod: Frack med vit väst, svarta lackskor samt ev. ordnar och medaljer.\n"
                "Ta med: Svart notpärm med vårrepertoaren komplett och inrepad.",
            ),
            (
                "Vårsittning på Kårallen",
                "fest",
                now + timedelta(days=24),
                4,
                "Kårallen, Campus Valla",
                EventVisibility.ALL_MEMBERS,
                [],
                True,
                None,
                "Klassisk vårsittning med trerätters, sånghäften och snapsvisor.\n\n"
                "Samling: 18:00 (insläpp från 17:30). Ange allergier/specialkost i din anmälan.",
            ),
            (
                "Vårturné till Uppsala",
                "resa",
                now + timedelta(days=30),
                48,
                "Uppsala",
                EventVisibility.ALL_MEMBERS,
                [],
                True,
                uppsala_tour,
                "Helgturné till Uppsala med gästkonsert, nationsbesök och vårsånger.\n\n"
                "Avresa fredag 15:10 från Linköping C. Boende och måltider ingår.",
            ),
            (
                "Valborgsfirande på Borggården (Helkör)",
                "sjungning",
                now + timedelta(days=38),
                2,
                "Linköpings slott, Borggården",
                EventVisibility.ALL_MEMBERS,
                [],
                True,
                None,
                "Traditionell valborgssjungning på Borggården tillsammans med publik.\n\n"
                "Samling: 19:30 i slottets arkad för insjungning.\n"
                "Klädkod: Frack eller mörk kostym samt studentmössa.\n"
                "Repertoar: Vårsånger ur stamrepertoaren (utantill).",
            ),
            (
                "Tisdagsrep — Sommarprogram",
                "rep",
                now + timedelta(days=45),
                2,
                "Musicum, Linköping",
                EventVisibility.ALL_MEMBERS,
                [],
                True,
                None,
                "Genomdrag av sommarens avtalsrepertoar.",
            ),
        ]

        answered_statuses = [
            RegistrationStatus.YES,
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
            tour_group,
            description,
        ) in rsvp_events_spec:
            event, _ = Event.objects.get_or_create(
                title=title,
                start_at=start_at,
                defaults={
                    "event_type": event_types[type_slug],
                    "end_at": start_at + timedelta(hours=hours),
                    "location": location,
                    "description": description,
                    "visibility": vis,
                    "signup_mode": SignupMode.RSVP if with_reglist else SignupMode.NONE,
                    "tour_group": tour_group,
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
                snapshot_reglist_invitees(reglist, [groups["koren"]])

                # Populate realistic responses across ~32 active singers
                for member in active_list[:32]:
                    if start_at > now and member.pk in keep_pending_ids:
                        continue
                    status = rng.choice(answered_statuses)
                    comment = (
                        rng.choice(RSVP_COMMENTS_YES)
                        if status == RegistrationStatus.YES
                        else (
                            rng.choice(RSVP_COMMENTS_MAYBE)
                            if status == RegistrationStatus.MAYBE
                            else rng.choice(RSVP_COMMENTS_NO)
                        )
                    )
                    Registration.objects.filter(reglist=reglist, member=member).update(
                        status=status,
                        comment=comment,
                    )

        # Ensure a clear RSVP "(ersätter ...)" substitute example on Vårkonsert i Domkyrkan
        konsert_rl = Reglist.objects.filter(
            event__title__icontains="Vårkonsert i Domkyrkan"
        ).first()
        if konsert_rl is not None:
            t1_candidates = [
                m
                for m in active_list
                if m.voice_part == VoicePart.T1 and m.pk not in keep_pending_ids
            ]
            if len(t1_candidates) >= 2:
                absent_t1, sub_t1 = t1_candidates[0], t1_candidates[1]
                Registration.objects.update_or_create(
                    reglist=konsert_rl,
                    member=absent_t1,
                    defaults={
                        "status": RegistrationStatus.NO,
                        "expected": True,
                        "comment": "Bortrest, sökt ersättare.",
                        "voice_part_snapshot": absent_t1.voice_part,
                    },
                )
                Registration.objects.update_or_create(
                    reglist=konsert_rl,
                    member=sub_t1,
                    defaults={
                        "status": RegistrationStatus.YES,
                        "expected": True,
                        "replacing_member": absent_t1,
                        "comment": "Hoppar in!",
                        "voice_part_snapshot": sub_t1.voice_part,
                    },
                )

        # Keep at most 7 pending signups for sangare & webbmaster so overflow is crisp
        for member in (members_by_key["sangare"], members_by_key["webbmaster"]):
            upcoming_pending = list(
                Registration.objects.filter(
                    member=member,
                    expected=True,
                    status=RegistrationStatus.PENDING,
                    reglist__event__start_at__gte=now,
                ).order_by("reglist__event__start_at")
            )
            for extra in upcoming_pending[7:]:
                extra.status = RegistrationStatus.YES
                extra.save(update_fields=["status"])

        # 2 External-link fester (Gemensamma fester via Google Forms)
        for title, days_ahead, location, form_id, description in [
            (
                "Gemensam vårfest med Linnea",
                27,
                "Nationernas Hus",
                "1FAIpQLSe-lkss-gemensam-varfest-demo",
                "Gemensam fest tillsammans med Linnea på Nationernas Hus!\n\n"
                "Eftersom festen arrangeras ihop med en annan förening sker anmälan, "
                "specialkost och dryckesval via det gemensamma Google-formuläret nedan.",
            ),
            (
                "Gemensam sommarfest med LiHtösen & Linnea",
                55,
                "Trädgårdsföreningen",
                "1FAIpQLSe-lkss-gemensam-sommarfest-demo",
                "Sommaravslutning och grillkväll i Trädgårdsföreningen tillsammans med "
                "LiHtösen och Linnea.\n\nAnmäl dig och ange ev. allergier i Google-formuläret.",
            ),
        ]:
            start_at = now + timedelta(days=days_ahead)
            Event.objects.get_or_create(
                title=title,
                start_at=start_at,
                defaults={
                    "event_type": event_types["fest"],
                    "end_at": start_at + timedelta(hours=5),
                    "location": location,
                    "description": description,
                    "visibility": EventVisibility.ALL_MEMBERS,
                    "signup_mode": SignupMode.EXTERNAL,
                    "external_signup_url": f"https://docs.google.com/forms/d/e/{form_id}/viewform",
                    "created_by": members_by_key["webbmaster"],
                },
            )

        # Past slot-based Brödsjungning (fully booked)
        past_brod_start = now - timedelta(days=11)
        past_brod, past_brod_created = Event.objects.get_or_create(
            title="Brödsjungning: Jubileumsmiddag (Avtalskör 2)",
            start_at=past_brod_start,
            defaults={
                "event_type": event_types["sjungning"],
                "end_at": past_brod_start + timedelta(hours=2),
                "location": "Linköpings Stadshotell",
                "description": (
                    "Avslutad avtalssjungning på Stadshotellet.\n\n"
                    "Samling: 18:00 i foajén. Klädkod: Frack med vit väst."
                ),
                "visibility": EventVisibility.ALL_MEMBERS,
                "signup_mode": SignupMode.SLOTS,
                "created_by": members_by_key["webbmaster"],
            },
        )
        if past_brod_created:
            for idx, m in enumerate(active_list[12:20]):
                EventSlot.objects.create(
                    event=past_brod,
                    voice_part=m.voice_part or VoicePart.T1,
                    member=m,
                    expected_member=m,
                    sort_order=10 + idx,
                )

        # 5 Nolle-P slot-based Sjungningar (all with rich Swedish descriptions)
        for idx, (title, days_ahead, location, description) in enumerate(
            [
                (
                    "Nolle-P-sjungning: Kårallen",
                    4,
                    "Kårallen",
                    "Lunchsjungning under Nolle-P i Kårallens ljusgård.\n\n"
                    "Samling: 15 min före start utanför stora entrén för snabb insjungning.\n"
                    "Klädkod: Valfri hel och ren klädsel samt studentmössa.\n"
                    "Repertoar: Stamrepertoar utantill (Sångarfanan, Studentsång, Serenad).",
                ),
                (
                    "Nolle-P-sjungning: Ryds Herrgård",
                    6,
                    "Ryds Herrgård",
                    "Kvällssjungning på [hg] (Ryds Herrgård) i samband med phadderisittning.\n\n"
                    "Samling: 18:15 i foajén en trappa upp.\n"
                    "Klädkod: Mörk kostym eller B-frack med studentmössa.\n"
                    "Repertoar: Stamrepertoar + 1–2 snapsvisor. Dryck bjuds efteråt.",
                ),
                (
                    "Nolle-P-sjungning: C-huset",
                    8,
                    "Campus Valla, C-huset",
                    "Överraskningssjungning i föreläsningssal C1 för nyantagna studenter.\n\n"
                    "Samling: 10 min före utsatt tid i korridoren utanför C1.\n"
                    "Klädkod: Vardagsklädsel + studentmössa.\n"
                    "Repertoar: Kort program (ca 10 min) ur stamrepertoaren utantill.",
                ),
                (
                    "Nolle-P-sjungning: Trädgårdsföreningen",
                    11,
                    "Trädgårdsföreningen",
                    "Utomhussjungning vid Belvederen i Trädgårdsföreningen under "
                    "mottagningspicknicken.\n\n"
                    "Samling: 15 min före start vid växthuset (ta med vattenflaska).\n"
                    "Klädkod: Udda kavaj / ljus sommarklädsel + studentmössa.\n"
                    "Repertoar: Vår- och sommarsånger utantill.",
                ),
                (
                    "Nolle-P-sjungning: Flamman",
                    13,
                    "Flamman",
                    "Kvällspub-sjungning på Flamman för nollan och faddrar.\n\n"
                    "Samling: 15 min före start vid garderoben.\n"
                    "Klädkod: Studentmössa och valfri pubvänlig klädsel.\n"
                    "Repertoar: Stamrepertoar utantill — räkna med högt tempo och glatt humör!",
                ),
            ]
        ):
            start_at = now + timedelta(days=days_ahead)
            ev, created = Event.objects.get_or_create(
                title=title,
                start_at=start_at,
                defaults={
                    "event_type": event_types["sjungning"],
                    "end_at": start_at + timedelta(hours=1),
                    "location": location,
                    "description": description,
                    "visibility": EventVisibility.ALL_MEMBERS,
                    "signup_mode": SignupMode.SLOTS,
                    "created_by": members_by_key["webbmaster"],
                },
            )
            if created:
                order = 10
                for part in [VoicePart.T1, VoicePart.T2, VoicePart.B1, VoicePart.B2]:
                    part_pool = [
                        m
                        for m in active_list
                        if m.voice_part == part and m.pk not in keep_pending_ids
                    ]
                    for slot_i in range(2):
                        assigned = None
                        if slot_i == 0 and idx % 2 == 0 and part_pool:
                            assigned = part_pool[idx % len(part_pool)]
                        EventSlot.objects.create(
                            event=ev,
                            voice_part=part,
                            member=assigned,
                            sort_order=order,
                        )
                        order += 10

        # 3 Upcoming Brödsjungningar (substitute example, open-slot example, fully-booked example)
        brod_specs = [
            (
                "Brödsjungning: Företagsmiddag (Avtalskör 1)",
                18,
                "Linköpings Konsert & Kongress",
                "Betald avtalssjungning (Avtalskör 1) under företagsmiddag i Garden-salen.\n\n"
                "Samling: 17:30 i logen bakom scenen för ombyte och insjungning.\n"
                "Klädkod: Frack med vit väst och svarta lackskor.\n"
                "Upplägg: Ca 20 min sångprogram i samband med varmrätten, därefter mat och "
                "dryck för sångarna. Avanmäl din plats i god tid om du behöver ersättare.",
                active_list[:8],
                True,
                False,
            ),
            (
                "Brödsjungning: Disputationsmiddag på Slottet (Avtalskör 2)",
                22,
                "Linköpings slott",
                "Betald avtalssjungning (Avtalskör 2) vid disputationsmiddag i Rikssalen.\n\n"
                "Samling: 18:15 vid slottsentrén.\n"
                "Klädkod: Frack med vit väst.\n"
                "Repertoar: Akademisk festrepertoar + serenader (ca 15 min).",
                active_list[8:16],
                False,
                True,  # leave one T1 slot open
            ),
            (
                "Brödsjungning: Jubileumsmiddag på Flygvapenmuseum (Avtalskör 3)",
                33,
                "Flygvapenmuseum, Malmslätt",
                "Betald avtalssjungning (Avtalskör 3) i stora flyghallen.\n\n"
                "Samling: 17:45 vid personalentrén (samåkning från Musicum 17:15).\n"
                "Klädkod: Frack med vit väst och svarta lackskor.",
                active_list[16:24],
                False,
                False,
            ),
        ]
        for (
            title,
            days_ahead,
            location,
            description,
            choir_slice,
            with_sub,
            leave_t1_open,
        ) in brod_specs:
            b_start = now + timedelta(days=days_ahead)
            b_ev, b_created = Event.objects.get_or_create(
                title=title,
                start_at=b_start,
                defaults={
                    "event_type": event_types["sjungning"],
                    "end_at": b_start + timedelta(hours=2),
                    "location": location,
                    "description": description,
                    "visibility": EventVisibility.ALL_MEMBERS,
                    "signup_mode": SignupMode.SLOTS,
                    "created_by": members_by_key["webbmaster"],
                },
            )
            if b_created:
                opened = False
                for idx, m in enumerate(choir_slice):
                    part = (
                        m.voice_part
                        if m.voice_part
                        in {VoicePart.T1, VoicePart.T2, VoicePart.B1, VoicePart.B2, VoicePart.DIR}
                        else VoicePart.T1
                    )
                    if with_sub and idx == 0:
                        sub = next(
                            (
                                cand
                                for cand in active_list[8:]
                                if cand.voice_part == part and cand.pk != m.pk
                            ),
                            None,
                        )
                        EventSlot.objects.create(
                            event=b_ev,
                            voice_part=part,
                            member=sub,
                            expected_member=m,
                            sort_order=10 + idx,
                        )
                    elif leave_t1_open and not opened and part == VoicePart.T1:
                        opened = True
                        EventSlot.objects.create(
                            event=b_ev,
                            voice_part=part,
                            member=None,
                            expected_member=m,
                            note="Ordinarie bortrest",
                            sort_order=10 + idx,
                        )
                    else:
                        EventSlot.objects.create(
                            event=b_ev,
                            voice_part=part,
                            member=m,
                            expected_member=m,
                            sort_order=10 + idx,
                        )

    @staticmethod
    def _make_monogram_portrait(
        initials: str,
        voice_part: str,
        bg_rgb: tuple[int, int, int],
        accent_rgb: tuple[int, int, int],
    ) -> bytes:
        width, height = 240, 300
        img = Image.new("RGB", (width, height), bg_rgb)
        draw = ImageDraw.Draw(img)

        # Subtle top/bottom gradient bands + gold frame
        for y in range(height):
            factor = y / height
            r = max(0, min(255, int(bg_rgb[0] * (1 - 0.18 * factor))))
            g = max(0, min(255, int(bg_rgb[1] * (1 - 0.18 * factor))))
            b = max(0, min(255, int(bg_rgb[2] * (1 - 0.18 * factor))))
            draw.line([(0, y), (width, y)], fill=(r, g, b))

        draw.rectangle((10, 10, width - 11, height - 11), outline=accent_rgb, width=2)
        cx, cy = width // 2, int(height * 0.44)
        rad = 68
        draw.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), outline=accent_rgb, width=4)

        font_big = _load_font(46)
        bbox = draw.textbbox((0, 0), initials, font=font_big)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        draw.text((cx - tw // 2, cy - th // 2 - 4), initials, fill=(253, 252, 249), font=font_big)

        if voice_part:
            font_small = _load_font(18)
            vb = draw.textbbox((0, 0), voice_part, font=font_small)
            vw, vh = vb[2] - vb[0], vb[3] - vb[1]
            pill_w = max(56, vw + 26)
            pill_h = vh + 14
            px1 = cx - pill_w // 2
            py1 = int(height * 0.77)
            draw.rounded_rectangle(
                (px1, py1, px1 + pill_w, py1 + pill_h),
                radius=12,
                fill=accent_rgb,
            )
            draw.text(
                (cx - vw // 2, py1 + 5),
                voice_part,
                fill=(19, 34, 56),
                font=font_small,
            )

        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()

    @staticmethod
    def _make_gallery_card(
        album_title: str,
        caption: str,
        bg_rgb: tuple[int, int, int],
        accent_rgb: tuple[int, int, int],
    ) -> bytes:
        width, height = 960, 600
        img = Image.new("RGB", (width, height), bg_rgb)
        draw = ImageDraw.Draw(img)

        for y in range(height):
            factor = y / height
            r = max(0, min(255, int(bg_rgb[0] * (1 - 0.25 * factor))))
            g = max(0, min(255, int(bg_rgb[1] * (1 - 0.25 * factor))))
            b = max(0, min(255, int(bg_rgb[2] * (1 - 0.25 * factor))))
            draw.line([(0, y), (width, y)], fill=(r, g, b))

        # Subtle concert-hall arch & gold framing
        draw.rectangle((24, 24, width - 25, height - 25), outline=accent_rgb, width=3)
        draw.arc((180, 60, width - 180, height + 120), start=180, end=360, fill=accent_rgb, width=2)
        draw.line([(80, height - 150), (width - 80, height - 150)], fill=accent_rgb, width=2)

        font_title = _load_font(28)
        font_cap = _load_font(36)
        draw.text((80, 80), "LINKÖPINGS STUDENTSÅNGARE", fill=accent_rgb, font=_load_font(18))
        draw.text((80, 120), album_title, fill=(253, 252, 249), font=font_title)
        draw.text((80, height - 120), caption, fill=(253, 252, 249), font=font_cap)

        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()

    def _seed_gallery_and_portraits(
        self,
        members_by_key: dict[str, Any],
        groups: dict[str, Group],
        *,
        photos_dir: str = "",
    ) -> None:
        local_portraits: list[Path] = []
        local_albums: list[Path] = []
        if photos_dir:
            base = Path(photos_dir)
            local_portraits = _collect_local_images(base / "portraits")
            local_albums = _collect_local_images(base / "albums") or _collect_local_images(base)

        portrait_palette = [
            ((19, 34, 56), (212, 170, 72)),
            ((29, 51, 84), (227, 191, 102)),
            ((23, 72, 54), (168, 219, 189)),
            ((86, 28, 46), (227, 191, 102)),
        ]
        portrait_targets: list[Member] = [
            members_by_key["webbmaster"],
            members_by_key["sangare"],
            members_by_key["gamling"],
            members_by_key["dirigent"],
            *members_by_key["active_list"][2:],
            *members_by_key["alumni_list"][1:5],
            *members_by_key["honorary_list"],
        ]
        for idx, member in enumerate(portrait_targets):
            if not member.photo:
                if idx < len(local_portraits):
                    src = local_portraits[idx]
                    member.photo.save(src.name, ContentFile(src.read_bytes()), save=True)
                else:
                    bg, acc = portrait_palette[idx % len(portrait_palette)]
                    initials = f"{member.first_name[:1]}{member.last_name[:1]}".upper()
                    png_bytes = self._make_monogram_portrait(initials, member.voice_part, bg, acc)
                    member.photo.save(
                        f"demo_portrait_{member.pk}.png",
                        ContentFile(png_bytes),
                        save=True,
                    )

        konsert_event = Event.objects.filter(title__icontains="Vårkonsert i Domkyrkan").first()
        fest_event = Event.objects.filter(title__icontains="Vårsittning").first()
        nolle_event = Event.objects.filter(title__icontains="Nolle-P-sjungning: Kårallen").first()

        albums_spec = [
            (
                "Vårkonsert i Domkyrkan",
                "Bilder från akustikprov, stämuppvärmning och vårkonserten i Linköpings domkyrka.",
                konsert_event,
                None,
                [
                    ("Genrep i mittskeppet", (19, 34, 56), (212, 170, 72)),
                    ("Stämuppvärmning före insläpp", (29, 51, 84), (227, 191, 102)),
                    ("Publiken intar bänkraderna", (22, 39, 64), (212, 170, 72)),
                    ("Konsertens finalackord", (14, 25, 43), (184, 140, 46)),
                    ("Eftersnack i sakristian", (29, 51, 84), (212, 170, 72)),
                ],
            ),
            (
                "Uppsalaturné 2027 — Förberedelser",
                "Resebilder, stationssjungning och sång på tåget mot Uppsala.",
                None,
                groups.get("uppsala-2027"),
                [
                    ("Avresa från Linköping C", (23, 89, 60), (138, 217, 180)),
                    ("Sjungning på nationen", (19, 34, 56), (138, 217, 180)),
                    ("Gemensam lunch i solen", (92, 66, 18), (240, 207, 125)),
                    ("Kvällskonsert i aulan", (19, 34, 56), (212, 170, 72)),
                ],
            ),
            (
                "Vårsittning & Spexkväll",
                "Stämningsbilder från vårens stora körsittning med sång och spex.",
                fest_event,
                None,
                [
                    ("Förrätt och sånghäften", (102, 28, 50), (242, 168, 190)),
                    ("Kvällens spex på scenen", (74, 26, 42), (227, 191, 102)),
                    ("Toastmaster tar ordet", (86, 28, 46), (212, 170, 72)),
                    ("Eftersläpp i baren", (19, 34, 56), (242, 168, 190)),
                ],
            ),
            (
                "Tallinn 2024 — Höstturné",
                "Gamla stan, färjan över Östersjön och gemensam konsert i Tallinn.",
                None,
                groups.get("tallinn-2024"),
                [
                    ("Ombord på Östersjöfärjan", (19, 34, 56), (168, 219, 189)),
                    ("Konsert i Niguliste kyrka", (29, 51, 84), (212, 170, 72)),
                    ("Stämsång på Rådhustorget", (23, 72, 54), (227, 191, 102)),
                    ("Avslutningsmiddag i Gamla stan", (74, 26, 42), (212, 170, 72)),
                ],
            ),
            (
                "Wales 2019 — Körfestival",
                "Tillbakablick från Llangollen International Musical Eisteddfod.",
                None,
                groups.get("wales-2019"),
                [
                    ("Tävlingsscenen i Llangollen", (23, 72, 54), (212, 170, 72)),
                    ("Pubsjungning i dalen", (19, 34, 56), (227, 191, 102)),
                    ("Gruppbild i frack", (29, 51, 84), (212, 170, 72)),
                    ("Prisutdelning på kvällen", (14, 25, 43), (227, 191, 102)),
                ],
            ),
            (
                "Nolle-P & Mottagning",
                "Glimtar från lunch- och kvällssjungningar för nya studenter på LiU.",
                nolle_event,
                None,
                [
                    ("Uppställning i Kårallens ljusgård", (124, 88, 18), (240, 207, 125)),
                    ("Serenad på Ryds Herrgård", (19, 34, 56), (212, 170, 72)),
                    ("Picknick i Trädgårdsföreningen", (23, 89, 60), (227, 191, 102)),
                    ("Sång i C-huset", (29, 51, 84), (240, 207, 125)),
                ],
            ),
        ]

        album_img_cursor = 0
        for title, descr, ev, tour, photos_spec in albums_spec:
            album, created = PhotoAlbum.objects.get_or_create(
                title=title,
                defaults={
                    "description": descr,
                    "event": ev,
                    "tour_group": tour,
                    "created_by": members_by_key["webbmaster"],
                },
            )
            if created:
                first_photo: Photo | None = None
                for p_idx, (caption, bg, acc) in enumerate(photos_spec):
                    photo = Photo(
                        album=album,
                        caption=caption,
                        uploaded_by=members_by_key["webbmaster"],
                    )
                    if album_img_cursor < len(local_albums):
                        src = local_albums[album_img_cursor]
                        album_img_cursor += 1
                        photo.image.save(src.name, ContentFile(src.read_bytes()), save=True)
                    else:
                        png_bytes = self._make_gallery_card(title, caption, bg, acc)
                        photo.image.save(
                            f"demo_album_{album.pk}_{p_idx}.png",
                            ContentFile(png_bytes),
                            save=True,
                        )
                    if first_photo is None:
                        first_photo = photo
                if first_photo is not None:
                    album.cover_photo = first_photo
                    album.save(update_fields=["cover_photo"])
