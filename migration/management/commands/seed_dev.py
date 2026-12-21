from __future__ import annotations

import io
import random
from datetime import date, timedelta
from typing import Any

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from faker import Faker
from PIL import Image, ImageDraw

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
    Organ,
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

# Canonical Arbetsordning 2027 roles:
# (slug, name, short_code, category, organ, expected_seats, vu_contact, email, order, description)
ROLES_SPEC: list[tuple[str, str, str, str, str, int, str, str, int, str]] = [
    # 1. Styrelse (ST)
    (
        "ordforande",
        "Ordförande",
        "O",
        RoleCategory.ELECTED,
        Organ.STYRELSE,
        1,
        "",
        "ordforande@lkss.test",
        10,
        "Sammankallande i styrelsen, leder styrelsens möten och för körens talan i större frågor.",
    ),
    (
        "vice-ordforande",
        "Vice ordförande",
        "VO",
        RoleCategory.ELECTED,
        Organ.STYRELSE,
        1,
        "",
        "vo@lkss.test",
        20,
        "Ordförandens ställföreträdare samt VU-ordförande. Leder VU och ansvarar för benålning.",
    ),
    (
        "dirigent",
        "Dirigent",
        "D",
        RoleCategory.ELECTED,
        Organ.STYRELSE,
        1,
        "",
        "dirigent@lkss.test",
        30,
        "Ansvarar för körens musikaliska ledning, repetitioner och framträdanden.",
    ),
    (
        "sekreterare",
        "Sekreterare",
        "S",
        RoleCategory.ELECTED,
        Organ.STYRELSE,
        1,
        "",
        "sekreterare@lkss.test",
        40,
        "För och arkiverar protokoll, sammanställer verksamhetsberättelse och "
        "skapar kalenderposter.",
    ),
    (
        "kassor",
        "Kassör",
        "K",
        RoleCategory.ELECTED,
        Organ.STYRELSE,
        1,
        "",
        "kassor@lkss.test",
        50,
        "Ansvarar för körens kassahållning, budget, bokföring, årsbokslut och inventarier.",
    ),
    (
        "styrelseledamot",
        "Styrelseledamot",
        "LS",
        RoleCategory.ELECTED,
        Organ.STYRELSE,
        2,
        "",
        "",
        60,
        "Deltar i styrelsens möten och driver styrelsens arbete framåt.",
    ),
    # 2. Verkställande utskott (VU) & Verkställande poster
    (
        "andre-vice-ordforande",
        "Andre vice ordförande",
        "AVO",
        RoleCategory.ELECTED,
        Organ.VU,
        1,
        "",
        "avo@lkss.test",
        70,
        "Operativt ansvarig för konserter, anmälningslistor, provsjungningar och "
        "stipendienominering.",
    ),
    (
        "bokningsansvarig",
        "Bokningsansvarig",
        "BA",
        RoleCategory.ELECTED,
        Organ.VU,
        1,
        "",
        "bokning@lkss.test",
        80,
        "Hanterar bokningsförfrågningar, avtalskörssystemet och sätter repertoar med dirigenten.",
    ),
    (
        "klubbmastare",
        "Klubbmästare",
        "KM",
        RoleCategory.ELECTED,
        Organ.VU,
        1,
        "",
        "klubbmastare@lkss.test",
        90,
        "Leder klubbmästeriet, planerar festkalendarium och ansvarar för Notstället i Ryd.",
    ),
    (
        "informationschef",
        "Informationschef",
        "PMC",
        RoleCategory.ELECTED,
        Organ.VU,
        1,
        "",
        "info@lkss.test",
        100,
        "Leder PMG och förmedlar information mellan PMG, Webbgrupp och VU.",
    ),
    (
        "vice-kassor",
        "Vice Kassör",
        "VK",
        RoleCategory.ELECTED,
        Organ.VU,
        1,
        "Kassör",
        "",
        110,
        "Stöttar kassören och agerar ekonomiskt bollplank (verkställande post under VU).",
    ),
    # 3. Musikutskott (MU) & Musikaliska poster
    (
        "musikutskottets-ordforande",
        "Musikutskottets ordförande",
        "SMU",
        RoleCategory.ELECTED,
        Organ.MUSIKUTSKOTT,
        1,
        "Vice ordförande",
        "smu@lkss.test",
        120,
        "Leder musikutskottets arbete och ansvarar för god framförhållning.",
    ),
    (
        "vice-dirigent",
        "Vice dirigent",
        "VD",
        RoleCategory.ELECTED,
        Organ.MUSIKUTSKOTT,
        1,
        "Vice ordförande",
        "",
        130,
        "Ersättare för dirigenten och ansvarig för stamrepertoarövningar för nyintagna.",
    ),
    (
        "stamledare-t1",
        "Stämledare T1",
        "SLT1",
        RoleCategory.ELECTED,
        Organ.MUSIKUTSKOTT,
        1,
        "Vice ordförande",
        "",
        140,
        "Sammanhållande i T1: närvaro, stämrep, faddrar och stämindelning.",
    ),
    (
        "stamledare-t2",
        "Stämledare T2",
        "SLT2",
        RoleCategory.ELECTED,
        Organ.MUSIKUTSKOTT,
        1,
        "Vice ordförande",
        "",
        141,
        "Sammanhållande i T2: närvaro, stämrep, faddrar och stämindelning.",
    ),
    (
        "stamledare-b1",
        "Stämledare B1",
        "SLB1",
        RoleCategory.ELECTED,
        Organ.MUSIKUTSKOTT,
        1,
        "Vice ordförande",
        "",
        142,
        "Sammanhållande i B1: närvaro, stämrep, faddrar och stämindelning.",
    ),
    (
        "stamledare-b2",
        "Stämledare B2",
        "SLB2",
        RoleCategory.ELECTED,
        Organ.MUSIKUTSKOTT,
        1,
        "Vice ordförande",
        "",
        143,
        "Sammanhållande i B2: närvaro, stämrep, faddrar och stämindelning.",
    ),
    (
        "notbibliotekarie",
        "Notbibliotekarie",
        "NB",
        RoleCategory.ELECTED,
        Organ.MUSIKUTSKOTT,
        1,
        "Vice ordförande",
        "noter@lkss.test",
        150,
        "Ansvarar för notbiblioteket, ut-/inlämning, notbeställningar och STIM-rapportering.",
    ),
    (
        "vice-notbibliotekarie",
        "Vice notbibliotekarie",
        "VNB",
        RoleCategory.ELECTED,
        Organ.MUSIKUTSKOTT,
        1,
        "Vice ordförande",
        "",
        160,
        "Bistår notbibliotekarien (musikalisk post under MU).",
    ),
    (
        "andre-vice-dirigent",
        "Andre vice dirigent",
        "AVD",
        RoleCategory.ELECTED,
        Organ.MUSIKUTSKOTT,
        1,
        "Vice ordförande",
        "",
        170,
        "Biträder vice dirigenten och dirigerar en av körens avtalskörer.",
    ),
    (
        "tredje-vice-dirigent",
        "Tredje vice dirigent",
        "TVD",
        RoleCategory.ELECTED,
        Organ.MUSIKUTSKOTT,
        1,
        "Vice ordförande",
        "",
        180,
        "Assisterar andre vice dirigent samt dirigerar en av körens avtalskörer.",
    ),
    (
        "koreograf",
        "Koreograf",
        "KO",
        RoleCategory.ELECTED,
        Organ.MUSIKUTSKOTT,
        1,
        "Vice ordförande",
        "",
        190,
        "Ansvarar för rörelser, in-/utgång och uppställningar på scen.",
    ),
    # 5. Profil- och marknadsföringsgrupp (PMG)
    (
        "redaktor",
        "Redaktör",
        "R",
        RoleCategory.ELECTED,
        Organ.PMG,
        1,
        "Informationschef",
        "",
        200,
        "Håller extern hemsida uppdaterad och publicerar texter i t.ex. Fracktuellt.",
    ),
    (
        "grafiskt-ansvarig",
        "Grafiskt ansvarig (Art Director)",
        "AD",
        RoleCategory.ELECTED,
        Organ.PMG,
        1,
        "Informationschef",
        "",
        210,
        "Designar affischer, programblad, merchandise och medaljer.",
    ),
    (
        "biljettforman",
        "Biljettförman",
        "BF",
        RoleCategory.ELECTED,
        Organ.PMG,
        1,
        "Informationschef",
        "",
        220,
        "Administrerar biljetthantering, tryckning, biljettrivare och redovisar till kassören.",
    ),
    (
        "informant",
        "Informant",
        "INF",
        RoleCategory.ELECTED,
        Organ.PMG,
        0,
        "Informationschef",
        "",
        230,
        "Ledamot i PMG utan fast post som deltar i marknadsföringsarbetet.",
    ),
    (
        "intendent",
        "Intendent",
        "IT",
        RoleCategory.ELECTED,
        Organ.PMG,
        1,
        "Kassör",
        "",
        240,
        "Ansvarar för lokaler, inventarier, lagerbok, iZettle och försäljning av profilartiklar.",
    ),
    # 6. Klubbmästeri (KMI)
    (
        "kaffepetter",
        "Kaffepetter",
        "KP",
        RoleCategory.OTHER,
        Organ.KLUBBMASTERI,
        0,
        "Klubbmästare",
        "",
        250,
        "Ansvarar för fika under repetitioner och evenemang i KMI.",
    ),
    (
        "snapshane",
        "Snapshane",
        "SH",
        RoleCategory.OTHER,
        Organ.KLUBBMASTERI,
        0,
        "Klubbmästare",
        "",
        260,
        "Ansvarar för snaps och dryckesarrangemang i KMI.",
    ),
    # 7. Webbgrupp (WG)
    (
        "webbmastare",
        "Webbmästare",
        "WM",
        RoleCategory.TECHNICAL,
        Organ.WEBBGRUPP,
        1,
        "Informationschef",
        "webbmaster@lkss.test",
        270,
        "Huvudansvarig för webbsidornas tekniska funktion samt implementering av ny teknik.",
    ),
    (
        "webbgruppsmedlem",
        "Webbgruppsmedlem",
        "WG",
        RoleCategory.TECHNICAL,
        Organ.WEBBGRUPP,
        0,
        "Informationschef",
        "",
        280,
        "Medlem i webbgruppen som stöttar utveckling och drift av körens webbtjänster.",
    ),
    # 8. Sponsgruppen (SG)
    (
        "sponsgruppsmedlem",
        "Sponsgruppsmedlem",
        "SG",
        RoleCategory.ELECTED,
        Organ.SPONSGRUPP,
        1,
        "Kassör",
        "",
        290,
        "Uppvaktar sponsorer och ser årligen över bidrag och stipendier.",
    ),
    # 9. Fristående funktionärer
    (
        "arkivarie",
        "Arkivarie",
        "A",
        RoleCategory.ELECTED,
        Organ.FRISTAENDE,
        1,
        "Sekreterare",
        "",
        300,
        "Arkiverar affischer, programblad, pressklipp, bilder och ljud-/videoupptagningar.",
    ),
    (
        "ceremonimastare",
        "Ceremonimästare",
        "CM",
        RoleCategory.ELECTED,
        Organ.FRISTAENDE,
        1,
        "Vice ordförande",
        "",
        310,
        "Ansvarar för traditioner, medaljer/stipendier samt utbildar nya sångare under wassailen.",
    ),
    (
        "kronikor",
        "Krönikör",
        "KR",
        RoleCategory.ELECTED,
        Organ.FRISTAENDE,
        1,
        "Sekreterare",
        "",
        320,
        "Dokumenterar konserter, turnéer, resor och andra händelser i skrift.",
    ),
    (
        "ljudtekniker",
        "Ljudtekniker",
        "JT",
        RoleCategory.ELECTED,
        Organ.FRISTAENDE,
        1,
        "Informationschef",
        "",
        330,
        "Spelar in konserter och framträdanden samt sänder rep via datorbordet i Musicum.",
    ),
    (
        "personalintendent",
        "Personalintendent",
        "PI",
        RoleCategory.ELECTED,
        Organ.FRISTAENDE,
        1,
        "Sekreterare",
        "",
        340,
        "Ansvarar för matrikeln, fotogalleri, jubilarer och Sveriges körförbund-uppgifter.",
    ),
    (
        "projektledare",
        "Projektledare",
        "PL",
        RoleCategory.PROJECT,
        Organ.FRISTAENDE,
        0,
        "Vice ordförande",
        "",
        350,
        "Leder större projekt (t.ex. Julkonsert, NSSS, Jubileum) och tillsätter projektgrupp.",
    ),
    (
        "konsertgeneral",
        "Konsertgeneral",
        "KG",
        RoleCategory.PROJECT,
        Organ.FRISTAENDE,
        0,
        "Vice ordförande",
        "",
        360,
        "Ansvarar för planering och praktiskt genomförande av en större konsertproduktion.",
    ),
    (
        "avtalskorsansvarig",
        "Avtalskörsansvarig",
        "AKA",
        RoleCategory.ELECTED,
        Organ.FRISTAENDE,
        1,
        "Bokningsansvarig",
        "",
        370,
        "Tar över kundkontakt och bemannar avtalssjungningens fyra grundbultar.",
    ),
    (
        "aggerare",
        "Aggerare",
        "AGGE",
        RoleCategory.ELECTED,
        Organ.FRISTAENDE,
        1,
        "Vice ordförande",
        "",
        380,
        "VU:s ståthållare och körens frifräsare för fokusområden som behöver förstärkning.",
    ),
    # 10. Valberedning (VB)
    (
        "sammankallande-valberedning",
        "Sammankallande ledamot",
        "SVB",
        RoleCategory.ELECTED,
        Organ.VALBEREDNING,
        1,
        "Vice ordförande",
        "valberedning@lkss.test",
        390,
        "Leder och delegerar arbetet inom valberedningen.",
    ),
    (
        "valberedningsledamot",
        "Valberedningsledamot",
        "VB",
        RoleCategory.ELECTED,
        Organ.VALBEREDNING,
        2,
        "Vice ordförande",
        "",
        400,
        "Tar fram förslag på kandidater till styrelse, utskott och funktionärer.",
    ),
    # 11. Revisorer (R)
    (
        "revisor",
        "Revisor",
        "R",
        RoleCategory.ELECTED,
        Organ.REVISORER,
        2,
        "",
        "",
        410,
        "Granskar räkenskaper, bokföring och protokoll inför vårmötet.",
    ),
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
        ["dirigent", "vice-dirigent", "andre-vice-dirigent", "tredje-vice-dirigent"],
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
            "ordforande",
            "vice-ordforande",
            "dirigent",
            "sekreterare",
            "kassor",
            "styrelseledamot",
        ],
        [],
    ),
    (
        "verkstallande-utskott",
        "Verkställande utskott",
        "vu@lkss.test",
        False,
        28,
        [
            "vice-ordforande",
            "dirigent",
            "sekreterare",
            "kassor",
            "andre-vice-ordforande",
            "bokningsansvarig",
            "klubbmastare",
            "informationschef",
        ],
        [],
    ),
    (
        "musikutskott",
        "Musikutskott",
        "mu@lkss.test",
        False,
        29,
        [
            "musikutskottets-ordforande",
            "dirigent",
            "vice-dirigent",
            "notbibliotekarie",
        ],
        ["stamledare"],
    ),
    (
        "intagningsnamnd",
        "Intagningsnämnd",
        "",
        False,
        35,
        ["dirigent", "vice-dirigent"],
        ["stamledare"],
    ),
    (
        "profil-och-marknadsforingsgrupp",
        "Profil- och marknadsföringsgrupp",
        "pmg@lkss.test",
        False,
        36,
        [
            "informationschef",
            "redaktor",
            "grafiskt-ansvarig",
            "biljettforman",
            "informant",
            "intendent",
        ],
        [],
    ),
    (
        "klubbmasteri",
        "Klubbmästeri",
        "kmi@lkss.test",
        False,
        37,
        ["klubbmastare"],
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
        "sponsgruppen",
        "Sponsgruppen",
        "spons@lkss.test",
        False,
        81,
        ["sponsgruppsmedlem"],
        [],
    ),
    (
        "valberedning",
        "Valberedning",
        "",
        False,
        82,
        ["sammankallande-valberedning", "valberedningsledamot"],
        [],
    ),
    (
        "revisorer",
        "Revisorer",
        "",
        False,
        83,
        ["revisor"],
        [],
    ),
    (
        "kalendarieadministratorer",
        "Kalendarieadministratörer",
        "",
        False,
        90,
        ["vice-ordforande", "andre-vice-ordforande", "sekreterare", "dirigent", "klubbmastare"],
        ["webbgrupp", "stamledare"],
    ),
    (
        "anmalningslisteadm",
        "Anmälningslisteadm",
        "",
        False,
        91,
        ["andre-vice-ordforande", "sekreterare", "personalintendent", "dirigent"],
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
        Faker.seed(2027)
        rng = random.Random(2027)

        members_by_key = self._seed_members(fake, rng)
        roles = self._seed_roles()
        groups = self._seed_groups(members_by_key)
        self._seed_role_assignments(members_by_key, roles)
        self._seed_events_and_reglists(members_by_key, groups, rng)
        self._seed_gallery_and_portraits(members_by_key, groups)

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

        # 32 active singers (8 per voice part)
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
        active_list: list[Member] = members_by_key["active_list"]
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

        # Current assignments (leaving a few standing roles intentionally vacant for /poster/)
        assignments = [
            (members_by_key["webbmaster"], roles["webbmastare"], current_year_start, None),
            (members_by_key["dirigent"], roles["dirigent"], date(2022, 9, 1), None),
            (active_list[2], roles["ordforande"], current_year_start, None),
            (active_list[3], roles["vice-ordforande"], current_year_start, None),
            (active_list[4], roles["sekreterare"], current_year_start, None),
            (active_list[5], roles["kassor"], current_year_start, None),
            (active_list[6], roles["styrelseledamot"], current_year_start, None),  # 1 of 2 filled
            (active_list[7], roles["andre-vice-ordforande"], current_year_start, None),
            (active_list[8], roles["bokningsansvarig"], current_year_start, None),
            (active_list[9], roles["klubbmastare"], current_year_start, None),
            (active_list[10], roles["informationschef"], current_year_start, None),
            (active_list[11], roles["musikutskottets-ordforande"], current_year_start, None),
            (active_list[12], roles["vice-dirigent"], current_year_start, None),
            (active_list[13], roles["stamledare-t1"], current_year_start, None),
            (active_list[14], roles["stamledare-t2"], current_year_start, None),
            (active_list[15], roles["stamledare-b1"], current_year_start, None),
            (active_list[16], roles["stamledare-b2"], current_year_start, None),
            (active_list[17], roles["notbibliotekarie"], current_year_start, None),
            (active_list[18], roles["personalintendent"], current_year_start, None),
            (active_list[19], roles["redaktor"], current_year_start, None),
            (active_list[20], roles["sammankallande-valberedning"], current_year_start, None),
            (active_list[21], roles["revisor"], current_year_start, None),
            (active_list[22], roles["revisor"], current_year_start, None),
        ]
        # Historical assignments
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

        # Bulletin-board announcements on Startsida
        for title, body, pinned in [
            (
                "Vårterminens repertoar & stämrep",
                "Alla noter till vårkonserten finns nu i Musicum. Glöm inte att svara på "
                "anmälningslistorna inför kommande rep.",
                True,
            ),
            (
                "Nolle-P-sjungningar öppna för anmälan",
                "Flera nya sjungningar under mottagningen ligger nu ute i Kalendariet. "
                "Hoppa in på din stämma!",
                False,
            ),
            (
                "Frackprovning nästa tisdag",
                "Ceremonimästaren finns på plats 17:30 före repet för nya sångare.",
                False,
            ),
        ]:
            Announcement.objects.get_or_create(
                title=title,
                defaults={
                    "body": body,
                    "is_pinned": pinned,
                    "author": members_by_key["webbmaster"],
                },
            )

        uppsala_tour, _ = Group.objects.get_or_create(
            slug="uppsala-2027",
            defaults={
                "name": "Uppsalaturné 2027",
                "kind": GroupKind.TOUR,
                "year": 2027,
                "sort_order": 205,
            },
        )
        GroupMembership.objects.get_or_create(
            group=uppsala_tour, member=members_by_key["webbmaster"]
        )
        GroupMembership.objects.get_or_create(group=uppsala_tour, member=members_by_key["sangare"])

        now = timezone.now().replace(minute=0, second=0, microsecond=0)
        rsvp_events_spec = [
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
            ),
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
                "Vårsittning på VilleValla",
                "fest",
                now + timedelta(days=24),
                4,
                "VilleValla Pub",
                EventVisibility.ALL_MEMBERS,
                [],
                True,
                None,
                "Klassisk vårsittning med trerätters, sång och snapsvisor på VilleValla Pub.\n\n"
                "Samling: 18:00 (insläpp från 17:30). Ange eventuella allergier eller specialkost "
                "i din anmälan.",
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
                "",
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
                "",
            ),
        ]

        active_list: list[Member] = members_by_key["active_list"]
        answered_statuses = [
            RegistrationStatus.YES,
            RegistrationStatus.YES,
            RegistrationStatus.NO,
            RegistrationStatus.MAYBE,
        ]
        keep_pending_ids = {
            members_by_key["sangare"].pk,
            members_by_key["webbmaster"].pk,
        }

        for item in rsvp_events_spec:
            (
                title,
                type_slug,
                start_at,
                hours,
                location,
                vis,
                target_slugs,
                with_reglist,
                tour_group,
                *rest,
            ) = item
            description = rest[0] if rest else ""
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
                for member in active_list[:12]:
                    if start_at > now and member.pk in keep_pending_ids:
                        continue
                    status = rng.choice(answered_statuses)
                    Registration.objects.filter(reglist=reglist, member=member).update(
                        status=status,
                        comment=(
                            "Kan bli sen 10 min" if status == RegistrationStatus.MAYBE else ""
                        ),
                    )

        # Gemensam fest with external Google Forms signup link
        gemensam_start = now + timedelta(days=27)
        Event.objects.get_or_create(
            title="Gemensam vårfest med Linnea",
            start_at=gemensam_start,
            defaults={
                "event_type": event_types["fest"],
                "end_at": gemensam_start + timedelta(hours=5),
                "location": "Nationernas Hus",
                "description": (
                    "Gemensam fest tillsammans med Linnea på Nationernas Hus!\n\n"
                    "Eftersom festen arrangeras ihop med en annan förening sker anmälan, "
                    "specialkost och dryckesval via det gemensamma Google-formuläret nedan."
                ),
                "visibility": EventVisibility.ALL_MEMBERS,
                "signup_mode": SignupMode.EXTERNAL,
                "external_signup_url": (
                    "https://docs.google.com/forms/d/e/1FAIpQLSe-lkss-gemensam-fest-demo/viewform"
                ),
                "created_by": members_by_key["webbmaster"],
            },
        )

        # Nolle-P slot-based Sjungningar (VVP Shift-style)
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
                    "Repertoar: Stamrepertoar + 1–2 snapsvisor. Dryck bjuds efter framträdandet.",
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
                    for slot_i in range(2):
                        assigned = None
                        if slot_i == 0 and idx % 2 == 0:
                            assigned = next(
                                (
                                    m
                                    for m in active_list
                                    if m.voice_part == part and m.pk not in keep_pending_ids
                                ),
                                None,
                            )
                        EventSlot.objects.create(
                            event=ev,
                            voice_part=part,
                            member=assigned,
                            sort_order=order,
                        )
                        order += 10

        # Brödsjungning (Avtalskör) with substitute example "(ersätter ...)"
        brod_start = now + timedelta(days=18)
        brod_ev, brod_created = Event.objects.get_or_create(
            title="Brödsjungning: Företagsmiddag (Avtalskör 1)",
            start_at=brod_start,
            defaults={
                "event_type": event_types["sjungning"],
                "end_at": brod_start + timedelta(hours=2),
                "location": "Linköpings Konsert & Kongress",
                "description": (
                    "Betald avtalssjungning (Avtalskör 1) under företagsmiddag i Garden-salen.\n\n"
                    "Samling: 17:30 i logen bakom scenen för ombyte och insjungning.\n"
                    "Klädkod: Frack med vit väst och svarta lackskor.\n"
                    "Upplägg: Ca 20 min sångprogram i samband med varmrätten, därefter mat och "
                    "dryck för sångarna. Avanmäl din plats i god tid om du behöver ersättare."
                ),
                "visibility": EventVisibility.ALL_MEMBERS,
                "signup_mode": SignupMode.SLOTS,
                "created_by": members_by_key["webbmaster"],
            },
        )
        if brod_created:
            avtal_members = list(active_list[:8])
            for idx, m in enumerate(avtal_members):
                part = (
                    m.voice_part
                    if m.voice_part
                    in {VoicePart.T1, VoicePart.T2, VoicePart.B1, VoicePart.B2, VoicePart.DIR}
                    else VoicePart.T1
                )
                if idx == 0:
                    sub = next(
                        (
                            cand
                            for cand in active_list[8:]
                            if cand.voice_part == part and cand.pk != m.pk
                        ),
                        None,
                    )
                    EventSlot.objects.create(
                        event=brod_ev,
                        voice_part=part,
                        member=sub,
                        expected_member=m,
                        sort_order=10 + idx,
                    )
                else:
                    EventSlot.objects.create(
                        event=brod_ev,
                        voice_part=part,
                        member=m,
                        expected_member=m,
                        sort_order=10 + idx,
                    )

    @staticmethod
    def _make_synthetic_png(
        width: int,
        height: int,
        bg_rgb: tuple[int, int, int],
        accent_rgb: tuple[int, int, int],
    ) -> bytes:
        img = Image.new("RGB", (width, height), bg_rgb)
        draw = ImageDraw.Draw(img)
        draw.ellipse(
            (width // 5, height // 6, width * 4 // 5, height * 5 // 6),
            fill=accent_rgb,
        )
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()

    def _seed_gallery_and_portraits(
        self,
        members_by_key: dict[str, Any],
        groups: dict[str, Group],
    ) -> None:
        # Seed synthetic portrait avatars for key accounts & first few active singers
        portrait_palette = [
            ((19, 34, 56), (184, 140, 46)),
            ((29, 51, 84), (212, 170, 72)),
            ((23, 89, 60), (138, 217, 180)),
            ((124, 34, 60), (242, 168, 190)),
        ]
        portrait_targets: list[Member] = [
            members_by_key["webbmaster"],
            members_by_key["sangare"],
            members_by_key["gamling"],
            members_by_key["dirigent"],
            *members_by_key["active_list"][:4],
        ]
        for idx, member in enumerate(portrait_targets):
            if not member.photo:
                bg, acc = portrait_palette[idx % len(portrait_palette)]
                png_bytes = self._make_synthetic_png(240, 300, bg, acc)
                member.photo.save(
                    f"seed_portrait_{member.pk}.png",
                    ContentFile(png_bytes),
                    save=True,
                )

        # Seed 3 synthetic photo albums
        uppsala_tour = Group.objects.filter(slug="uppsala-2027").first()
        konsert_event = Event.objects.filter(title__icontains="Vårkonsert").first()
        fest_event = Event.objects.filter(title__icontains="Vårsittning").first()

        albums_spec = [
            (
                "Vårkonsert i Domkyrkan",
                "Bilder från genrep och vårkonserten i Linköpings domkyrka.",
                konsert_event,
                None,
                [
                    ("Genrep i mittskeppet", (19, 34, 56), (212, 170, 72)),
                    ("Stämuppvärmning före insläpp", (29, 51, 84), (227, 191, 102)),
                    ("Konsertens finalackord", (14, 25, 43), (184, 140, 46)),
                ],
            ),
            (
                "Uppsalaturné 2027 — Förberedelser",
                "Resebilder och sång på tåget mot Uppsala.",
                None,
                uppsala_tour,
                [
                    ("Avresa från Linköping C", (23, 89, 60), (138, 217, 180)),
                    ("Sjungning på nationen", (19, 34, 56), (138, 217, 180)),
                    ("Gemensam lunch i solen", (124, 88, 18), (240, 207, 125)),
                ],
            ),
            (
                "Vårsittning på VilleValla",
                "Stämningsbilder från vårens stora körsittning.",
                fest_event,
                None,
                [
                    ("Förrätt och sånghäften", (124, 34, 60), (242, 168, 190)),
                    ("Kvällens spex", (74, 26, 42), (227, 191, 102)),
                    ("Eftersläpp i baren", (19, 34, 56), (242, 168, 190)),
                ],
            ),
        ]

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
                    png_bytes = self._make_synthetic_png(800, 520, bg, acc)
                    photo = Photo(
                        album=album,
                        caption=caption,
                        uploaded_by=members_by_key["webbmaster"],
                    )
                    photo.image.save(
                        f"seed_album_{album.pk}_{p_idx}.png",
                        ContentFile(png_bytes),
                        save=True,
                    )
                    if first_photo is None:
                        first_photo = photo
                if first_photo is not None:
                    album.cover_photo = first_photo
                    album.save(update_fields=["cover_photo"])
