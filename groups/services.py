from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from django.db.models import QuerySet
from django.utils import timezone

from groups.models import (
    Group,
    GroupKind,
    GroupMembership,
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
