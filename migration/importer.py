from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, time
from typing import Any

from django.utils.text import slugify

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
    extract_local_part,
)
from members.managers import normalize_member_email
from members.models import (
    ContactMethod,
    Member,
    MembershipStatus,
    VoicePart,
    generate_calendar_token,
)
from migration.legacy_parser import (
    STOCKHOLM_TZ,
    parse_legacy_date,
    parse_legacy_datetime,
)

OBSOLETE_SUBTRACTED_GROUPS = {
    "avlidna",
    "fracktuellt-vägrare",
    "larmlista (utan kort)",
    "saknar avtalskör",
    "inaktiva i avtalskörer",
    "larmlista musicum",
    "larmlista kören",
}

SYSTEM_GROUP_RULES: dict[str, tuple[str, bool, int]] = {
    "kören": (SystemRule.KOREN, False, 10),
    "stämma t1": (SystemRule.STAMMA_T1, True, 30),
    "stämma t2": (SystemRule.STAMMA_T2, True, 31),
    "stämma b1": (SystemRule.STAMMA_B1, True, 32),
    "stämma b2": (SystemRule.STAMMA_B2, True, 33),
    "tjänstlediga": (SystemRule.TJANSTLEDIGA, True, 40),
    "gamlingar": (SystemRule.GAMLINGAR, True, 50),
    "hedersmedlemmar": (SystemRule.HEDERSMEDLEMMAR, True, 60),
    "fracktuelltmottagare": (SystemRule.FRACKTUELLT, False, 70),
}

MATRIKEL_DERIVED_NAMES = {
    "styrelse",
    "dirigenter",
    "v.s.o.p.",
    "noviser",
}

TECHNICAL_ROLE_NAMES = {
    "webbmästare",
    "webbgruppsmedlem",
    "matrikeladministratörer",
    "länkadministratörer",
    "postmaster",
}

_TOUR_YEAR_RE = re.compile(r"(19\d{2}|20\d{2})$")

_VOICE_PART_MAP = {
    "t1": VoicePart.T1,
    "t2": VoicePart.T2,
    "b1": VoicePart.B1,
    "b2": VoicePart.B2,
    "dir": VoicePart.DIR,
}

_CONTACT_METHOD_MAP = {
    "email": ContactMethod.EMAIL,
    "paper": ContactMethod.PAPER,
    "none": ContactMethod.NONE,
}

_REG_STATE_MAP = {
    "yes": RegistrationStatus.YES,
    "no": RegistrationStatus.NO,
    "unknown": RegistrationStatus.MAYBE,
}


@dataclass
class ImportReport:
    members_created: int = 0
    members_updated: int = 0
    roles_created: int = 0
    roles_updated: int = 0
    groups_created: int = 0
    groups_updated: int = 0
    groups_skipped: int = 0
    events_created: int = 0
    events_updated: int = 0
    events_skipped: int = 0
    reglists_created: int = 0
    reglists_updated: int = 0
    registrations_synced: int = 0
    warnings: list[str] = field(default_factory=list)


def _unique_slug(model_cls: type[Role | Group | EventType], name: str, legacy_id: int) -> str:
    base = slugify(name)[:70] or f"item-{legacy_id}"
    candidate = base
    counter = 2
    while model_cls.objects.filter(slug=candidate).exclude(legacy_id=legacy_id).exists():
        candidate = f"{base[:65]}-{counter}"
        counter += 1
    return candidate


def _infer_voice_part(raw_part: str | None, user_group_names: set[str]) -> str:
    cleaned = (raw_part or "").strip().lower()
    if cleaned in _VOICE_PART_MAP:
        return _VOICE_PART_MAP[cleaned]
    for group_name, part in [
        ("stämma t1", VoicePart.T1),
        ("stämma t2", VoicePart.T2),
        ("stämma b1", VoicePart.B1),
        ("stämma b2", VoicePart.B2),
    ]:
        if group_name in user_group_names:
            return part
    return ""


def _infer_membership_status(
    user_group_names: set[str],
    quit_date: Any,
    voice_part: str,
) -> str:
    if "tjänstlediga" in user_group_names:
        return MembershipStatus.ON_LEAVE
    if "hedersmedlemmar" in user_group_names:
        return MembershipStatus.HONORARY
    if "gamlingar" in user_group_names:
        return MembershipStatus.ALUMNUS
    if "lihkörens vänner" in user_group_names:
        return MembershipStatus.FRIEND
    if quit_date is not None and not any(
        g in user_group_names for g in ("stämma t1", "stämma t2", "stämma b1", "stämma b2")
    ):
        return MembershipStatus.ALUMNUS
    if voice_part or any(
        g in user_group_names for g in ("stämma t1", "stämma t2", "stämma b1", "stämma b2")
    ):
        return MembershipStatus.ACTIVE
    return MembershipStatus.ACTIVE


def _claim_unique_email(
    raw_email: str | None,
    used_local_parts: set[str],
    name: str,
    report: ImportReport,
) -> str:
    cleaned = (raw_email or "").strip().lower()
    if not cleaned or "@" not in cleaned:
        return ""
    local = extract_local_part(cleaned)
    if local in used_local_parts:
        report.warnings.append(
            f"Dublett av e-postlokaldel '{local}' för '{name}' ({cleaned}) — hoppar över adress."
        )
        return ""
    used_local_parts.add(local)
    return cleaned


def import_legacy_data(tables: dict[str, list[dict[str, Any]]]) -> ImportReport:
    """Idempotently import parsed legacyweb MySQL tables into Django models."""
    report = ImportReport()

    # Pass 1: Pre-scan legacy groups & memberships
    legacy_groups_by_id: dict[int, dict[str, Any]] = {
        int(row["group_id"]): row for row in tables.get("groups", [])
    }
    user_group_names: dict[int, set[str]] = defaultdict(set)
    for row in tables.get("group_member", []):
        gid = int(row["group_id"])
        uid = int(row["user_id"])
        g_row = legacy_groups_by_id.get(gid)
        if g_row and g_row.get("derived") != "yes":
            user_group_names[uid].add(str(g_row["name"]).strip().lower())

    # Pass 2: Import user -> Member
    members_by_legacy_id: dict[int, Member] = {}
    for row in tables.get("user", []):
        legacy_id = int(row["user_id"])
        u_groups = user_group_names.get(legacy_id, set())

        email = normalize_member_email(row.get("email_address"))
        if email and Member.objects.filter(email=email).exclude(legacy_id=legacy_id).exists():
            report.warnings.append(
                f"Krock på e-post '{email}' för legacy user_id={legacy_id}; sparar utan e-post."
            )
            email = None

        deceased_date = parse_legacy_date(row.get("deceased_date"))
        member_date = parse_legacy_date(row.get("member_date"))
        quit_date = parse_legacy_date(row.get("quit_date"))
        voice_part = _infer_voice_part(row.get("part"), u_groups)
        status = _infer_membership_status(u_groups, quit_date, voice_part)
        in_avlidna = "avlidna" in u_groups
        if in_avlidna and deceased_date is None:
            report.warnings.append(
                f"Användare legacy_id={legacy_id} ligger i 'Avlidna' utan deceased_date."
            )

        raw_password = str(row.get("password") or "").strip()
        can_login = bool(
            email
            and deceased_date is None
            and not in_avlidna
            and raw_password != ""
            and status
            in {
                MembershipStatus.ACTIVE,
                MembershipStatus.ON_LEAVE,
                MembershipStatus.ALUMNUS,
                MembershipStatus.HONORARY,
            }
        )

        token = str(row.get("calendar_token") or "").strip()
        if (
            not token
            or Member.objects.filter(calendar_token=token).exclude(legacy_id=legacy_id).exists()
        ):
            token = generate_calendar_token()

        addr_extra = " / ".join(
            part.strip()
            for part in (row.get("address_2"), row.get("address_3"))
            if part and str(part).strip()
        )
        raw_contact = str(row.get("contact_method") or "").strip().lower()
        contact_method = _CONTACT_METHOD_MAP.get(raw_contact, ContactMethod.EMAIL)

        defaults: dict[str, Any] = {
            "legacy_username": str(row.get("username") or "").strip()[:50],
            "email": email,
            "is_active": can_login,
            "first_name": str(row.get("firstname") or "").strip()[:50],
            "last_name": str(row.get("lastname") or "").strip()[:50],
            "nickname": str(row.get("nickname") or "").strip()[:50],
            "title": str(row.get("title") or "").strip()[:50],
            "membership_status": status,
            "voice_part": voice_part,
            "start_term": str(row.get("start_term") or "").strip()[:10],
            "member_date": member_date,
            "quit_date": quit_date,
            "deceased_date": deceased_date,
            "binder_number": row.get("binder_number"),
            "personal_number": str(row.get("personal_number") or "").strip()[:15],
            "phone_mobile": str(row.get("phone_cellular") or "").strip()[:50],
            "phone_home": str(row.get("phone_home") or "").strip()[:50],
            "phone_work": str(row.get("phone_work") or "").strip()[:50],
            "address_line1": str(row.get("address_1") or "").strip()[:100],
            "address_line2": addr_extra[:100],
            "postal_address": str(row.get("postal_address") or "").strip()[:100],
            "country": str(row.get("country") or "").strip()[:50] or "Sverige",
            "company": str(row.get("company") or "").strip()[:100],
            "website": str(row.get("url") or "").strip()[:200],
            "contact_method": contact_method,
            "receives_fracktuellt": "fracktuellt-vägrare" not in u_groups,
            "wont_eat": str(row.get("wont_eat") or "").strip()[:200],
            "notable_skills": str(row.get("notable_skills") or "").strip(),
            "bio": str(row.get("miscellaneous") or "").strip(),
            "calendar_token": token,
        }

        member, created = Member.objects.update_or_create(
            legacy_id=legacy_id,
            defaults=defaults,
        )
        if created:
            member.set_unusable_password()
            member.save(update_fields=["password"])
            report.members_created += 1
        else:
            report.members_updated += 1
        members_by_legacy_id[legacy_id] = member

    # Pass 3: Import groups -> Role / Group
    used_local_parts: set[str] = set()
    roles_by_legacy_id: dict[int, Role] = {}
    groups_by_legacy_id: dict[int, Group] = {}
    system_group_legacy_ids: set[int] = set()

    for gid, row in legacy_groups_by_id.items():
        name = str(row["name"]).strip()
        lower = name.lower()

        if lower in OBSOLETE_SUBTRACTED_GROUPS:
            report.groups_skipped += 1
            continue

        # Built-in system rules
        matched_rule: tuple[str, bool, int] | None = None
        if lower.startswith("aktiva"):
            matched_rule = (SystemRule.AKTIVA, False, 20)
        elif lower in SYSTEM_GROUP_RULES:
            matched_rule = SYSTEM_GROUP_RULES[lower]

        if matched_rule is not None:
            rule, show_matrikel, order = matched_rule
            email_addr = _claim_unique_email(
                row.get("email_address"), used_local_parts, name, report
            )
            group, created = Group.objects.update_or_create(
                legacy_id=gid,
                defaults={
                    "name": name,
                    "slug": _unique_slug(Group, name, gid),
                    "kind": GroupKind.DERIVED,
                    "system_rule": rule,
                    "email_address": email_addr,
                    "description": str(row.get("comment") or "").strip(),
                    "show_in_matrikel": show_matrikel,
                    "sort_order": order,
                },
            )
            groups_by_legacy_id[gid] = group
            system_group_legacy_ids.add(gid)
            if created:
                report.groups_created += 1
            else:
                report.groups_updated += 1
            continue

        is_derived = row.get("derived") == "yes"
        is_role = (not is_derived) and row.get("type") == "role"

        if is_role:
            email_addr = _claim_unique_email(
                row.get("email_address"), used_local_parts, name, report
            )
            category = (
                RoleCategory.TECHNICAL if lower in TECHNICAL_ROLE_NAMES else RoleCategory.ELECTED
            )
            role, created = Role.objects.update_or_create(
                legacy_id=gid,
                defaults={
                    "name": name,
                    "slug": _unique_slug(Role, name, gid),
                    "category": category,
                    "email_address": email_addr,
                    "description": str(row.get("comment") or "").strip(),
                },
            )
            roles_by_legacy_id[gid] = role
            if created:
                report.roles_created += 1
            else:
                report.roles_updated += 1
            continue

        # Classify Group
        tour_match = _TOUR_YEAR_RE.search(name)
        year: int | None = None
        if is_derived:
            kind = GroupKind.DERIVED
        elif tour_match:
            kind = GroupKind.TOUR
            year = int(tour_match.group(1))
        elif lower.startswith("avtalskör"):
            kind = GroupKind.CONTRACT_CHOIR
        else:
            kind = GroupKind.MANUAL

        email_addr = _claim_unique_email(row.get("email_address"), used_local_parts, name, report)
        group, created = Group.objects.update_or_create(
            legacy_id=gid,
            defaults={
                "name": name,
                "slug": _unique_slug(Group, name, gid),
                "kind": kind,
                "year": year,
                "email_address": email_addr,
                "description": str(row.get("comment") or "").strip(),
                "show_in_matrikel": lower in MATRIKEL_DERIVED_NAMES,
            },
        )
        groups_by_legacy_id[gid] = group
        if created:
            report.groups_created += 1
        else:
            report.groups_updated += 1

    # Wire group_member rows
    for row in tables.get("group_member", []):
        gid = int(row["group_id"])
        uid = int(row["user_id"])
        member = members_by_legacy_id.get(uid)
        if member is None:
            continue
        if gid in roles_by_legacy_id:
            RoleAssignment.objects.get_or_create(
                member=member,
                role=roles_by_legacy_id[gid],
                start_date=None,
                end_date=None,
            )
        elif gid in groups_by_legacy_id:
            group = groups_by_legacy_id[gid]
            if group.kind != GroupKind.DERIVED:
                GroupMembership.objects.get_or_create(group=group, member=member)

    # Wire derived_group_definition (additive only)
    for row in tables.get("derived_group_definition", []):
        gid = int(row["group_id"])
        op = str(row["operation"]).strip().lower()
        operand_id = int(row["operand_group_id"])
        if gid in system_group_legacy_ids:
            continue
        parent = groups_by_legacy_id.get(gid)
        if parent is None:
            continue
        if op == "subtract":
            report.warnings.append(
                f"Ignorerar subtraktionsregel i '{parent.name}' "
                f"(operand legacy group_id={operand_id})."
            )
            continue
        if operand_id in roles_by_legacy_id:
            parent.included_roles.add(roles_by_legacy_id[operand_id])
        elif operand_id in groups_by_legacy_id and operand_id != gid:
            parent.included_groups.add(groups_by_legacy_id[operand_id])

    # Pass 4: Import event_type, event, additional_info, can_view
    event_types_by_legacy_id: dict[int, EventType] = {}
    for row in tables.get("event_type", []):
        et_id = int(row["event_type_id"])
        name = str(row.get("name") or f"Typ {et_id}").strip()[:80]
        et, _ = EventType.objects.update_or_create(
            legacy_id=et_id,
            defaults={"name": name, "slug": _unique_slug(EventType, name, et_id)},
        )
        event_types_by_legacy_id[et_id] = et

    default_event_type = next(iter(event_types_by_legacy_id.values()), None)

    additional_by_event: dict[int, list[str]] = defaultdict(list)
    for row in tables.get("additional_info", []):
        eid = row.get("event_id")
        if eid is not None:
            label = str(row.get("type") or "Info").strip()
            desc = str(row.get("description") or "").strip()
            if desc:
                additional_by_event[int(eid)].append(f"{label}: {desc}")

    can_view_by_event: dict[int, list[int]] = defaultdict(list)
    for row in tables.get("can_view", []):
        can_view_by_event[int(row["event_id"])].append(int(row["group_id"]))

    events_by_legacy_id: dict[int, Event] = {}
    for row in tables.get("event", []):
        eid = int(row["event_id"])
        start_at = parse_legacy_datetime(row.get("start_date"))
        if start_at is None:
            report.events_skipped += 1
            report.warnings.append(f"Hoppar över event_id={eid} p.g.a. ogiltigt startdatum.")
            continue

        end_at = parse_legacy_datetime(row.get("end_date"))
        if end_at is None or end_at < start_at:
            end_at = start_at
            report.warnings.append(f"Justerade end_date till start_date för event_id={eid}.")

        et = event_types_by_legacy_id.get(int(row["event_type"])) or default_event_type
        if et is None:
            et, _ = EventType.objects.get_or_create(slug="ovrigt", defaults={"name": "Övrigt"})
            default_event_type = et

        description_parts = [str(row.get("description") or "").strip()]
        description_parts.extend(additional_by_event.get(eid, []))
        description = "\n\n".join(part for part in description_parts if part)

        visibility = (
            EventVisibility.GROUPS
            if str(row.get("visibility") or "").strip().lower() == "groups"
            else EventVisibility.ALL_MEMBERS
        )
        creator = members_by_legacy_id.get(int(row["creator"])) if row.get("creator") else None

        event, created = Event.objects.update_or_create(
            legacy_id=eid,
            defaults={
                "title": str(row.get("title") or "").strip()[:200],
                "description": description,
                "event_type": et,
                "start_at": start_at,
                "end_at": end_at,
                "is_all_day": bool(row.get("timeless")),
                "location": str(row.get("place") or "").strip()[:200],
                "visibility": visibility,
                "ical_sequence": int(row.get("sequence_nr") or 0),
                "created_by": creator,
            },
        )
        audience = [
            groups_by_legacy_id[gid]
            for gid in can_view_by_event.get(eid, [])
            if gid in groups_by_legacy_id
        ]
        event.audience_groups.set(audience)
        events_by_legacy_id[eid] = event
        if created:
            report.events_created += 1
        else:
            report.events_updated += 1

    # Pass 5: Import reglist, reglist_participant, reglist_registration
    reglists_by_legacy_id: dict[int, Reglist] = {}
    for row in tables.get("reglist", []):
        rl_id = int(row["reglist_id"])
        eid = int(row["event_id"]) if row.get("event_id") else None
        event = events_by_legacy_id.get(eid) if eid else None

        reg_date = parse_legacy_date(row.get("last_reg_date"))
        deadline = (
            datetime.combine(reg_date, time(23, 59), tzinfo=STOCKHOLM_TZ) if reg_date else None
        )
        admin_gid = int(row["admin_group"]) if row.get("admin_group") else None
        admin_group = groups_by_legacy_id.get(admin_gid) if admin_gid else None

        reglist, created = Reglist.objects.update_or_create(
            legacy_id=rl_id,
            defaults={
                "event": event,
                "name": str(row.get("name") or "").strip()[:200],
                "description": str(row.get("description") or "").strip(),
                "deadline": deadline,
                "comment_label": str(row.get("infoheader") or "Kommentar").strip()[:80],
                "admin_group": admin_group,
            },
        )
        reglists_by_legacy_id[rl_id] = reglist
        if created:
            report.reglists_created += 1
        else:
            report.reglists_updated += 1

    for row in tables.get("reglist_participant", []):
        rl = reglists_by_legacy_id.get(int(row["reglist_id"]))
        group = groups_by_legacy_id.get(int(row["group_id"]))
        if rl and group:
            ReglistTargetGroup.objects.update_or_create(
                reglist=rl,
                group=group,
                defaults={"expected": str(row.get("expected") or "yes") == "yes"},
            )

    for row in tables.get("reglist_registration", []):
        rl = reglists_by_legacy_id.get(int(row["reglist_id"]))
        member = members_by_legacy_id.get(int(row["user_id"]))
        if rl and member:
            state = _REG_STATE_MAP.get(
                str(row.get("state") or "unknown").lower(),
                RegistrationStatus.MAYBE,
            )
            Registration.objects.update_or_create(
                reglist=rl,
                member=member,
                defaults={
                    "status": state,
                    "comment": str(row.get("info") or "").strip(),
                },
            )
            report.registrations_synced += 1

    return report
