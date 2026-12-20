from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from django.db.models import QuerySet
from django.http import HttpRequest
from django.utils import timezone

from groups.models import (
    Group,
    GroupKind,
    GroupMembership,
    Organ,
    Role,
    RoleAssignment,
    SystemRule,
    extract_local_part,
)
from members.models import ContactMethod, Member, MembershipStatus, VoicePart

DIRECTOR_ROLE_SLUGS = ("dirigent", "dirigent-1-vice", "dirigent-2-vice")

VOICE_RULE_MAP = {
    SystemRule.STAMMA_T1: VoicePart.T1,
    SystemRule.STAMMA_T2: VoicePart.T2,
    SystemRule.STAMMA_B1: VoicePart.B1,
    SystemRule.STAMMA_B2: VoicePart.B2,
}


@dataclass(frozen=True, slots=True)
class MailingListEntry:
    local_part: str
    email_address: str
    source_type: str  # "role" | "group"
    source_name: str
    slug: str


class GroupResolver:
    """In-memory bulk group & role membership resolver (4 constant SQL queries per instance)."""

    def __init__(self, on_date: date | None = None) -> None:
        self.on_date = on_date or timezone.localdate()
        self._cache: dict[int, set[int]] = {}

        # 1. Load all members (single query)
        self.living_members: dict[int, dict[str, object]] = {}
        for m in Member.objects.filter(deceased_date__isnull=True).values(
            "id",
            "email",
            "voice_part",
            "membership_status",
            "receives_fracktuellt",
            "contact_method",
        ):
            self.living_members[m["id"]] = m
        self.living_ids: set[int] = set(self.living_members.keys())

        # 2. Load all groups & M2M edges (3 lightweight queries)
        self.groups_by_id: dict[int, dict[str, object]] = {}
        self.group_id_by_slug: dict[str, int] = {}
        for g in Group.objects.values(
            "id",
            "slug",
            "name",
            "kind",
            "system_rule",
            "email_address",
            "email_aliases",
        ):
            self.groups_by_id[g["id"]] = g
            self.group_id_by_slug[g["slug"]] = g["id"]

        self.included_roles_by_group: dict[int, list[int]] = defaultdict(list)
        for group_id, role_id in Group.included_roles.through.objects.values_list(
            "group_id", "role_id"
        ):
            self.included_roles_by_group[group_id].append(role_id)

        self.included_groups_by_group: dict[int, list[int]] = defaultdict(list)
        for from_id, to_id in Group.included_groups.through.objects.values_list(
            "from_group_id", "to_group_id"
        ):
            self.included_groups_by_group[from_id].append(to_id)

        # 3. Load explicit GroupMemberships (single query)
        self.direct_members_by_group: dict[int, set[int]] = defaultdict(set)
        for group_id, member_id in GroupMembership.objects.values_list("group_id", "member_id"):
            self.direct_members_by_group[group_id].add(member_id)

        # 4. Load active RoleAssignments & Role slugs/emails (2 tiny queries)
        self.role_members: dict[int, set[int]] = defaultdict(set)
        self.role_id_by_slug: dict[str, int] = {}
        self.roles_with_email: list[tuple[int, str]] = []
        for r_id, r_slug, r_email in Role.objects.values_list("id", "slug", "email_address"):
            self.role_id_by_slug[r_slug] = r_id
            if r_email:
                self.roles_with_email.append((r_id, r_email))

        for role_id, member_id in (
            RoleAssignment.objects.active(self.on_date)
            .filter(member__deceased_date__isnull=True)
            .values_list("role_id", "member_id")
        ):
            self.role_members[role_id].add(member_id)

    def _resolve_system_rule(self, rule: str) -> set[int]:
        if rule == SystemRule.KOREN:
            voices = {VoicePart.T1, VoicePart.T2, VoicePart.B1, VoicePart.B2, VoicePart.DIR}
            singers = {
                mid
                for mid, m in self.living_members.items()
                if m["membership_status"] == MembershipStatus.ACTIVE and m["voice_part"] in voices
            }
            dir_role_ids = [
                self.role_id_by_slug[s] for s in DIRECTOR_ROLE_SLUGS if s in self.role_id_by_slug
            ]
            dirs = {
                mid
                for rid in dir_role_ids
                for mid in self.role_members.get(rid, ())
                if self.living_members.get(mid, {}).get("membership_status")
                == MembershipStatus.ACTIVE
            }
            return singers | dirs

        if rule == SystemRule.AKTIVA:
            base = {
                mid
                for mid, m in self.living_members.items()
                if m["membership_status"] in (MembershipStatus.ACTIVE, MembershipStatus.ON_LEAVE)
            }
            board_id = self.group_id_by_slug.get("styrelse")
            if board_id is not None:
                base |= self.member_ids(board_id)
            return base

        if rule == SystemRule.TJANSTLEDIGA:
            return {
                mid
                for mid, m in self.living_members.items()
                if m["membership_status"] == MembershipStatus.ON_LEAVE
            }

        if rule == SystemRule.GAMLINGAR:
            return {
                mid
                for mid, m in self.living_members.items()
                if m["membership_status"] == MembershipStatus.ALUMNUS
            }

        if rule == SystemRule.HEDERSMEDLEMMAR:
            return {
                mid
                for mid, m in self.living_members.items()
                if m["membership_status"] == MembershipStatus.HONORARY
            }

        if rule in VOICE_RULE_MAP:
            vp = VOICE_RULE_MAP[rule]
            return {
                mid
                for mid, m in self.living_members.items()
                if m["membership_status"] == MembershipStatus.ACTIVE and m["voice_part"] == vp
            }

        if rule == SystemRule.FRACKTUELLT:
            allowed = {
                MembershipStatus.ACTIVE,
                MembershipStatus.ON_LEAVE,
                MembershipStatus.ALUMNUS,
                MembershipStatus.HONORARY,
            }
            return {
                mid
                for mid, m in self.living_members.items()
                if m["membership_status"] in allowed
                and m["receives_fracktuellt"]
                and m["contact_method"] != ContactMethod.NONE
            }

        return set()

    def member_ids(self, group_id: int, _visited: set[int] | None = None) -> set[int]:
        if group_id in self._cache:
            return self._cache[group_id]
        visited = set() if _visited is None else _visited
        if group_id in visited:
            return set()
        g = self.groups_by_id.get(group_id)
        if g is None:
            return set()

        visited_next = visited | {group_id}
        ids = set(self.direct_members_by_group.get(group_id, ()))

        if g["kind"] == GroupKind.DERIVED:
            if g["system_rule"]:
                ids |= self._resolve_system_rule(str(g["system_rule"]))
            for rid in self.included_roles_by_group.get(group_id, ()):
                ids |= self.role_members.get(rid, set())
            for child_id in self.included_groups_by_group.get(group_id, ()):
                ids |= self.member_ids(child_id, _visited=visited_next)
            ids &= self.living_ids

        if _visited is None:
            self._cache[group_id] = ids
        return ids

    def member_ids_by_slug(self, slug: str) -> set[int]:
        gid = self.group_id_by_slug.get(slug)
        return self.member_ids(gid) if gid is not None else set()

    def member_in_slug(self, member_id: int, slug: str) -> bool:
        return member_id in self.member_ids_by_slug(slug)

    def member_in_any_slug(self, member_id: int, slugs: Iterable[str]) -> bool:
        return any(self.member_in_slug(member_id, slug) for slug in slugs)

    def mailing_list_recipients(self, address_or_local_part: str) -> list[str]:
        target_local = extract_local_part(address_or_local_part)
        if not target_local:
            return []
        mids: set[int] = set()
        for rid, r_email in self.roles_with_email:
            if extract_local_part(r_email) == target_local:
                mids |= self.role_members.get(rid, set())
        for gid, g in self.groups_by_id.items():
            raw_aliases = str(g["email_aliases"] or "")
            addrs = [
                str(g["email_address"] or ""),
                *[a.strip() for a in raw_aliases.replace("\n", ",").split(",") if a.strip()],
            ]
            if any(a and extract_local_part(a) == target_local for a in addrs):
                mids |= self.member_ids(gid)
        emails = []
        for mid in mids:
            m = self.living_members.get(mid)
            if m and m["email"]:
                emails.append(str(m["email"]).strip().lower())
        return sorted({e for e in emails if e})


def get_request_resolver(request: HttpRequest | None) -> GroupResolver:
    """Return a per-request cached GroupResolver (or a fresh one if request is None)."""
    if request is None:
        return GroupResolver()
    cached = getattr(request, "_lkss_group_resolver", None)
    if cached is None:
        cached = GroupResolver()
        request._lkss_group_resolver = cached  # type: ignore[attr-defined]
    return cached


def member_in_any_slug(
    member: Member, slugs: Iterable[str], resolver: GroupResolver | None = None
) -> bool:
    if resolver is not None:
        return resolver.member_in_any_slug(member.pk, slugs)
    return any(member_in_group(member, slug) for slug in slugs)


def _resolve_system_rule_member_ids(rule: str, on_date: date) -> set[int]:
    living = Member.objects.filter(deceased_date__isnull=True)

    if rule == SystemRule.KOREN:
        singer_ids = set(
            living.filter(
                membership_status=MembershipStatus.ACTIVE,
                voice_part__in=[
                    VoicePart.T1,
                    VoicePart.T2,
                    VoicePart.B1,
                    VoicePart.B2,
                    VoicePart.DIR,
                ],
            ).values_list("id", flat=True)
        )
        director_ids = set(
            RoleAssignment.objects.active(on_date)
            .filter(
                role__slug__in=DIRECTOR_ROLE_SLUGS,
                member__deceased_date__isnull=True,
                member__membership_status=MembershipStatus.ACTIVE,
            )
            .values_list("member_id", flat=True)
        )
        return singer_ids | director_ids

    if rule == SystemRule.AKTIVA:
        base_ids = set(
            living.filter(
                membership_status__in=[MembershipStatus.ACTIVE, MembershipStatus.ON_LEAVE],
            ).values_list("id", flat=True)
        )
        board = Group.objects.filter(slug="styrelse").first()
        if board is not None:
            base_ids |= resolve_group_member_ids(board, on_date=on_date)
        return base_ids

    if rule == SystemRule.TJANSTLEDIGA:
        return set(
            living.filter(membership_status=MembershipStatus.ON_LEAVE).values_list("id", flat=True)
        )

    if rule == SystemRule.GAMLINGAR:
        return set(
            living.filter(membership_status=MembershipStatus.ALUMNUS).values_list("id", flat=True)
        )

    if rule == SystemRule.HEDERSMEDLEMMAR:
        return set(
            living.filter(membership_status=MembershipStatus.HONORARY).values_list("id", flat=True)
        )

    if rule in VOICE_RULE_MAP:
        return set(
            living.filter(
                membership_status=MembershipStatus.ACTIVE,
                voice_part=VOICE_RULE_MAP[rule],
            ).values_list("id", flat=True)
        )

    if rule == SystemRule.FRACKTUELLT:
        return set(
            living.filter(
                membership_status__in=[
                    MembershipStatus.ACTIVE,
                    MembershipStatus.ON_LEAVE,
                    MembershipStatus.ALUMNUS,
                    MembershipStatus.HONORARY,
                ],
                receives_fracktuellt=True,
            )
            .exclude(contact_method=ContactMethod.NONE)
            .values_list("id", flat=True)
        )

    return set()


def resolve_group_member_ids(
    group: Group,
    on_date: date | None = None,
    _visited: set[int] | None = None,
) -> set[int]:
    """Resolve member IDs for any Group using pure additive unions (cycle-safe)."""
    target_date = on_date or timezone.localdate()
    visited = set() if _visited is None else _visited
    if group.pk in visited:
        return set()
    visited.add(group.pk)

    member_ids: set[int] = set(
        GroupMembership.objects.filter(group=group).values_list("member_id", flat=True)
    )

    if group.kind == GroupKind.DERIVED:
        if group.system_rule:
            member_ids |= _resolve_system_rule_member_ids(group.system_rule, target_date)

        role_ids = list(group.included_roles.values_list("id", flat=True))
        if role_ids:
            member_ids |= set(
                RoleAssignment.objects.active(target_date)
                .filter(role_id__in=role_ids, member__deceased_date__isnull=True)
                .values_list("member_id", flat=True)
            )

        for child in group.included_groups.all():
            member_ids |= resolve_group_member_ids(child, on_date=target_date, _visited=visited)

        # Operational derived groups never include deceased members
        if member_ids:
            member_ids = set(
                Member.objects.filter(
                    id__in=member_ids,
                    deceased_date__isnull=True,
                ).values_list("id", flat=True)
            )

    return member_ids


def resolve_group_members(group: Group, on_date: date | None = None) -> QuerySet[Member]:
    """Return a Member QuerySet for all resolved members of a Group."""
    ids = resolve_group_member_ids(group, on_date=on_date)
    return Member.objects.filter(id__in=ids).order_by("last_name", "first_name")


def member_in_group(
    member: Member,
    group_slug: str,
    on_date: date | None = None,
) -> bool:
    """Return True if the member belongs to the group identified by slug."""
    group = Group.objects.filter(slug=group_slug).first()
    if group is None:
        return False
    return member.pk in resolve_group_member_ids(group, on_date=on_date)


def list_mailing_lists() -> list[MailingListEntry]:
    """Return all configured Role and Group mailing-list addresses."""
    entries: list[MailingListEntry] = []

    for role in Role.objects.exclude(email_address=""):
        entries.append(
            MailingListEntry(
                local_part=extract_local_part(role.email_address),
                email_address=role.email_address.lower(),
                source_type="role",
                source_name=role.name,
                slug=role.slug,
            )
        )

    for group in Group.objects.all():
        addresses = [group.email_address, *group.alias_list]
        for addr in addresses:
            if addr:
                entries.append(
                    MailingListEntry(
                        local_part=extract_local_part(addr),
                        email_address=addr.lower(),
                        source_type="group",
                        source_name=group.name,
                        slug=group.slug,
                    )
                )

    return sorted(entries, key=lambda item: item.local_part)


def resolve_mailing_list_recipients(
    address_or_local_part: str,
    on_date: date | None = None,
) -> list[str]:
    """Resolve unique, living member email addresses for a Role or Group mailing list."""
    target_date = on_date or timezone.localdate()
    target_local = extract_local_part(address_or_local_part)
    if not target_local:
        return []

    member_ids: set[int] = set()

    for role in Role.objects.exclude(email_address=""):
        if extract_local_part(role.email_address) == target_local:
            member_ids |= set(
                RoleAssignment.objects.active(target_date)
                .filter(role=role, member__deceased_date__isnull=True)
                .values_list("member_id", flat=True)
            )

    for group in Group.objects.all():
        addresses = [group.email_address, *group.alias_list]
        if any(addr and extract_local_part(addr) == target_local for addr in addresses):
            member_ids |= resolve_group_member_ids(group, on_date=target_date)

    if not member_ids:
        return []

    emails = (
        Member.objects.filter(
            id__in=member_ids,
            deceased_date__isnull=True,
            email__isnull=False,
        )
        .exclude(email="")
        .values_list("email", flat=True)
    )
    return sorted({email.strip().lower() for email in emails if email and email.strip()})


def is_known_sender(email: str) -> bool:
    """Return True if email belongs to any living member (used for spam/hold checks)."""
    cleaned = email.strip().lower()
    if not cleaned:
        return False
    return Member.objects.filter(
        email__iexact=cleaned,
        deceased_date__isnull=True,
    ).exists()


def members_missing_contract_choir(on_date: date | None = None) -> QuerySet[Member]:
    """Active Kören singers who are not in any CONTRACT_CHOIR group."""
    target_date = on_date or timezone.localdate()
    koren = Group.objects.filter(slug="koren").first()
    if koren is None:
        return Member.objects.none()

    koren_ids = resolve_group_member_ids(koren, on_date=target_date)
    contract_member_ids = set(
        GroupMembership.objects.filter(group__kind=GroupKind.CONTRACT_CHOIR).values_list(
            "member_id", flat=True
        )
    )
    director_ids = set(
        RoleAssignment.objects.active(target_date)
        .filter(role__slug="dirigent")
        .values_list("member_id", flat=True)
    )
    missing_ids = koren_ids - contract_member_ids - director_ids
    return Member.objects.filter(id__in=missing_ids).order_by("last_name", "first_name")


def inactive_contract_choir_members(on_date: date | None = None) -> QuerySet[Member]:
    """Members assigned to a CONTRACT_CHOIR group who are not currently in Kören."""
    target_date = on_date or timezone.localdate()
    koren = Group.objects.filter(slug="koren").first()
    koren_ids = resolve_group_member_ids(koren, on_date=target_date) if koren else set()

    contract_member_ids = set(
        GroupMembership.objects.filter(group__kind=GroupKind.CONTRACT_CHOIR).values_list(
            "member_id", flat=True
        )
    )
    inactive_ids = contract_member_ids - koren_ids
    return Member.objects.filter(id__in=inactive_ids).order_by("last_name", "first_name")


@dataclass(frozen=True, slots=True)
class OrganSpec:
    organ: str
    title: str
    short_code: str
    group_slug: str | None
    vu_contact: str
    associated_label: str


ORGAN_SECTIONS: tuple[OrganSpec, ...] = (
    OrganSpec(Organ.STYRELSE, "Styrelse", "ST", "styrelse", "", ""),
    OrganSpec(
        Organ.VU,
        "Verkställande utskott",
        "VU",
        "verkstallande-utskott",
        "",
        "Verkställande poster",
    ),
    OrganSpec(
        Organ.MUSIKUTSKOTT,
        "Musikutskott",
        "MU",
        "musikutskott",
        "Vice ordförande",
        "Musikaliska poster",
    ),
    OrganSpec(
        Organ.INTAGNINGSNAMND,
        "Intagningsnämnd",
        "IN",
        "intagningsnamnd",
        "Andre vice ordförande",
        "",
    ),
    OrganSpec(
        Organ.PMG,
        "Profil- och marknadsföringsgrupp",
        "PMG",
        "profil-och-marknadsforingsgrupp",
        "Informationschef",
        "",
    ),
    OrganSpec(
        Organ.KLUBBMASTERI,
        "Klubbmästeri",
        "KMI",
        "klubbmasteri",
        "Klubbmästare",
        "Övriga poster i KMI",
    ),
    OrganSpec(Organ.WEBBGRUPP, "Webbgrupp", "WG", "webbgrupp", "Informationschef", ""),
    OrganSpec(Organ.SPONSGRUPP, "Sponsgruppen", "SG", "sponsgruppen", "Kassör", ""),
    OrganSpec(Organ.FRISTAENDE, "Fristående funktionärer", "", None, "", ""),
    OrganSpec(Organ.VALBEREDNING, "Valberedning", "VB", "valberedning", "Vice ordförande", ""),
    OrganSpec(Organ.REVISORER, "Revisorer", "R", "revisorer", "", ""),
)


def _collect_group_roles(
    group: Group,
    groups_by_id: dict[int, Group] | None = None,
    _visited: set[int] | None = None,
) -> list[Role]:
    """Recursively collect active Role objects included by a derived Group."""
    visited = set() if _visited is None else _visited
    if group.pk in visited:
        return []
    visited.add(group.pk)

    roles_by_id: dict[int, Role] = {
        role.pk: role for role in group.included_roles.all() if role.is_active_role
    }
    for child in group.included_groups.all():
        resolved_child = groups_by_id.get(child.pk, child) if groups_by_id else child
        for role in _collect_group_roles(
            resolved_child, groups_by_id=groups_by_id, _visited=visited
        ):
            roles_by_id.setdefault(role.pk, role)

    return sorted(roles_by_id.values(), key=lambda r: (r.sort_order, r.name))


def _build_role_item(
    role: Role,
    assignments_by_role: dict[int, list[RoleAssignment]],
) -> dict[str, object]:
    assignments = assignments_by_role.get(role.pk, [])
    active_count = len(assignments)
    vacant_seats = max(0, role.expected_seats - active_count)
    return {
        "role": role,
        "assignments": assignments,
        "active_count": active_count,
        "expected_seats": role.expected_seats,
        "vacant_seats": vacant_seats,
        "is_vacant": vacant_seats > 0,
        "is_partially_vacant": vacant_seats > 0 and active_count > 0,
    }


def build_positions_overview(
    on_date: date | None = None,
    *,
    only_vacant: bool = False,
) -> dict[str, object]:
    """Build Arbetsordning 2027 organ sections with holders and vacancy status."""
    target_date = on_date or timezone.localdate()

    assignments_by_role: dict[int, list[RoleAssignment]] = defaultdict(list)
    active_assignments = (
        RoleAssignment.objects.active(target_date)
        .filter(member__deceased_date__isnull=True, role__is_active_role=True)
        .select_related("member", "role")
        .order_by("member__last_name", "member__first_name")
    )
    for ra in active_assignments:
        assignments_by_role[ra.role_id].append(ra)

    all_groups = list(Group.objects.prefetch_related("included_roles", "included_groups"))
    groups_by_id = {g.pk: g for g in all_groups}
    groups_by_slug = {g.slug: g for g in all_groups}
    roles_by_organ: dict[str, list[Role]] = defaultdict(list)
    for role in (
        Role.objects.filter(is_active_role=True)
        .exclude(primary_organ="")
        .order_by("sort_order", "name")
    ):
        roles_by_organ[role.primary_organ].append(role)

    sections: list[dict[str, object]] = []
    seen_standing_roles: dict[int, dict[str, object]] = {}

    for spec in ORGAN_SECTIONS:
        group = groups_by_slug.get(spec.group_slug) if spec.group_slug else None
        core_roles_raw = (
            _collect_group_roles(group, groups_by_id=groups_by_id) if group is not None else []
        )
        core_ids = {r.pk for r in core_roles_raw}
        associated_roles_raw = [
            r for r in roles_by_organ.get(spec.organ, []) if r.pk not in core_ids
        ]

        core_items = [_build_role_item(r, assignments_by_role) for r in core_roles_raw]
        associated_items = [_build_role_item(r, assignments_by_role) for r in associated_roles_raw]

        for item in [*core_items, *associated_items]:
            role_obj: Role = item["role"]  # type: ignore[assignment]
            if role_obj.expected_seats > 0:
                seen_standing_roles[role_obj.pk] = item

        if only_vacant:
            core_items = [item for item in core_items if item["is_vacant"]]
            associated_items = [item for item in associated_items if item["is_vacant"]]
            if not core_items and not associated_items:
                continue
        elif not core_items and not associated_items:
            continue

        sections.append(
            {
                "organ": spec.organ,
                "title": spec.title,
                "short_code": spec.short_code,
                "email_address": group.email_address if group else "",
                "vu_contact": spec.vu_contact,
                "associated_label": spec.associated_label,
                "core_roles": core_items,
                "associated_roles": associated_items,
            }
        )

    standing_role_count = len(seen_standing_roles)
    vacant_role_count = sum(1 for item in seen_standing_roles.values() if item["is_vacant"])
    filled_role_count = standing_role_count - vacant_role_count

    return {
        "sections": sections,
        "standing_role_count": standing_role_count,
        "filled_role_count": filled_role_count,
        "vacant_role_count": vacant_role_count,
    }


def can_manage_positions(member: Member, resolver: GroupResolver | None = None) -> bool:
    """Return True if member can assign or end role mandates directly on /poster/."""
    if member.is_superuser or member.is_staff:
        return True
    slugs = ("styrelse", "valberedning", "webbgrupp")
    if resolver is not None:
        return resolver.member_in_any_slug(member.pk, slugs)
    return (
        member_in_group(member, "styrelse")
        or member_in_group(member, "valberedning")
        or member_in_group(member, "webbgrupp")
    )


def build_single_role_item(role: Role, on_date: date | None = None) -> dict[str, object]:
    """Build the display item dict for a single Role with its active RoleAssignments."""
    target_date = on_date or timezone.localdate()
    assignments = list(
        RoleAssignment.objects.active(target_date)
        .filter(role=role, member__deceased_date__isnull=True)
        .select_related("member")
        .order_by("member__last_name", "member__first_name")
    )
    return _build_role_item(role, {role.pk: assignments})
