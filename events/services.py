from __future__ import annotations

import calendar
from datetime import UTC, date, timedelta

from django.db.models import QuerySet
from django.utils import timezone

from events.models import (
    Event,
    EventSlot,
    EventVisibility,
    Registration,
    RegistrationStatus,
    Reglist,
    SignupMode,
)
from groups.models import Group
from groups.services import GroupResolver, member_in_group, resolve_group_member_ids
from members.models import Member, MembershipStatus

SWEDISH_MONTHS = [
    "",
    "Januari",
    "Februari",
    "Mars",
    "April",
    "Maj",
    "Juni",
    "Juli",
    "Augusti",
    "September",
    "Oktober",
    "November",
    "December",
]
SWEDISH_WEEKDAYS = ["Mån", "Tis", "Ons", "Tor", "Fre", "Lör", "Sön"]


def can_manage_events(member: Member, resolver: GroupResolver | None = None) -> bool:
    """Return True if member can create, edit, or delete calendar events."""
    if member.is_superuser or member.is_staff:
        return True
    if resolver is not None:
        return resolver.member_in_slug(member.pk, "kalendarieadministratorer")
    return member_in_group(member, "kalendarieadministratorer")


def can_manage_reglist(
    member: Member,
    reglist: Reglist,
    resolver: GroupResolver | None = None,
) -> bool:
    """Return True if member can administer the given reglist (e.g. post-deadline edits)."""
    if member.is_superuser or member.is_staff:
        return True
    if resolver is not None:
        if resolver.member_in_slug(member.pk, "anmalningslisteadm"):
            return True
        if reglist.admin_group_id is not None:
            return member.pk in resolver.member_ids(reglist.admin_group_id)
        return False
    if member_in_group(member, "anmalningslisteadm"):
        return True
    if reglist.admin_group is not None and member_in_group(member, reglist.admin_group.slug):
        return True
    return False


def can_manage_announcements(member: Member, resolver: GroupResolver | None = None) -> bool:
    """Return True if member can post, edit, pin, or delete Startsida announcements."""
    if member.is_superuser or member.is_staff:
        return True
    slugs = ("styrelse", "verkstallande-utskott", "webbgrupp")
    if resolver is not None:
        return resolver.member_in_any_slug(member.pk, slugs)
    return (
        member_in_group(member, "styrelse")
        or member_in_group(member, "verkstallande-utskott")
        or member_in_group(member, "webbgrupp")
    )


def can_view_event(
    member: Member,
    event: Event,
    resolver: GroupResolver | None = None,
    *,
    is_event_admin: bool | None = None,
) -> bool:
    """Return True if member is allowed to see the given event."""
    if event.visibility == EventVisibility.ALL_MEMBERS:
        return True
    admin = is_event_admin if is_event_admin is not None else can_manage_events(member, resolver)
    if admin:
        return True
    if resolver is not None:
        return any(member.pk in resolver.member_ids(g.pk) for g in event.audience_groups.all())
    return any(
        member.pk in resolve_group_member_ids(group) for group in event.audience_groups.all()
    )


def visible_events_for_member(
    member: Member,
    queryset: QuerySet[Event] | None = None,
    resolver: GroupResolver | None = None,
) -> list[Event]:
    """Filter an Event queryset to events visible to the given member."""
    qs = queryset if queryset is not None else Event.objects.all()
    qs = qs.select_related("event_type", "tour_group").prefetch_related("audience_groups")
    active_resolver = resolver or GroupResolver()
    is_admin = can_manage_events(member, active_resolver)
    return [
        event
        for event in qs
        if can_view_event(member, event, active_resolver, is_event_admin=is_admin)
    ]


def snapshot_reglist_invitees(reglist: Reglist, groups: list[Group]) -> None:
    """Snapshot individual member invitations onto a Reglist so future choir changes never
    retroactively alter historical unanswered lists."""
    resolver = GroupResolver()
    expected_ids: set[int] = set()
    for group in groups:
        expected_ids |= resolver.member_ids(group.pk)

    members = Member.objects.filter(id__in=expected_ids, deceased_date__isnull=True)
    existing_by_mid = {
        reg.member_id: reg for reg in reglist.registrations.filter(member_id__in=expected_ids)
    }
    to_create: list[Registration] = []
    to_update: list[Registration] = []
    for m in members:
        reg = existing_by_mid.get(m.pk)
        if reg is None:
            to_create.append(
                Registration(
                    reglist=reglist,
                    member=m,
                    status=RegistrationStatus.PENDING,
                    expected=True,
                    voice_part_snapshot=m.voice_part or "",
                )
            )
        elif not reg.expected:
            reg.expected = True
            if not reg.voice_part_snapshot:
                reg.voice_part_snapshot = m.voice_part or ""
            to_update.append(reg)

    if to_create:
        Registration.objects.bulk_create(to_create, ignore_conflicts=True)
    if to_update:
        Registration.objects.bulk_update(to_update, ["expected", "voice_part_snapshot"])

    # Clean up still-pending rows for removed target members; never delete answered rows.
    reglist.registrations.filter(
        expected=True,
        status=RegistrationStatus.PENDING,
    ).exclude(member_id__in=expected_ids).delete()


def member_can_claim_slot(
    member: Member,
    slot: EventSlot,
    *,
    user_has_slot: bool | None = None,
) -> bool:
    """Return True if member is eligible to claim an empty EventSlot.

    Enforces active membership, strict own-voice-part matching, and at most one slot per event.
    """
    if slot.member_id is not None:
        return False
    if member.membership_status != MembershipStatus.ACTIVE:
        return False
    if not member.voice_part or member.voice_part != slot.voice_part:
        return False
    if user_has_slot is not None:
        return not user_has_slot
    if EventSlot.objects.filter(event_id=slot.event_id, member=member).exists():
        return False
    return True


def pending_signups_for_member(
    member: Member,
    resolver: GroupResolver | None = None,
) -> list[dict[str, object]]:
    """Return upcoming visible events where member has a PENDING expected Registration."""
    now = timezone.now()
    regs = list(
        Registration.objects.filter(
            member=member,
            expected=True,
            status=RegistrationStatus.PENDING,
            reglist__event__isnull=False,
            reglist__event__start_at__gte=now,
        )
        .select_related("reglist", "reglist__event", "reglist__event__event_type")
        .prefetch_related("reglist__event__audience_groups")
        .order_by("reglist__deadline", "reglist__event__start_at")
    )
    active_resolver = resolver or GroupResolver()
    is_admin = can_manage_events(member, active_resolver)
    items: list[dict[str, object]] = []
    for reg in regs:
        event = reg.reglist.event
        if event is None or not can_view_event(
            member, event, active_resolver, is_event_admin=is_admin
        ):
            continue
        deadline_passed = bool(reg.reglist.deadline and now > reg.reglist.deadline)
        items.append(
            {
                "event": event,
                "reglist": reg.reglist,
                "registration": reg,
                "deadline": reg.reglist.deadline,
                "deadline_passed": deadline_passed,
            }
        )
    return items


def open_slot_sjungningar_for_member(
    member: Member,
    resolver: GroupResolver | None = None,
) -> list[dict[str, object]]:
    """Return upcoming slot-based Sjungning events with an open slot in member's voice_part."""
    if not member.voice_part or member.membership_status != MembershipStatus.ACTIVE:
        return []
    now = timezone.now()
    qs = (
        Event.objects.filter(
            signup_mode=SignupMode.SLOTS,
            start_at__gte=now,
        )
        .select_related("event_type")
        .prefetch_related("audience_groups", "slots")
        .order_by("start_at")
    )
    active_resolver = resolver or GroupResolver()
    is_admin = can_manage_events(member, active_resolver)
    items: list[dict[str, object]] = []
    for event in qs:
        if not can_view_event(member, event, active_resolver, is_event_admin=is_admin):
            continue
        slots = list(event.slots.all())
        if any(s.member_id == member.pk for s in slots):
            continue
        open_slot = next(
            (s for s in slots if s.member_id is None and s.voice_part == member.voice_part),
            None,
        )
        if open_slot is not None:
            open_count = sum(
                1 for s in slots if s.member_id is None and s.voice_part == member.voice_part
            )
            items.append(
                {
                    "event": event,
                    "open_slot": open_slot,
                    "open_count": open_count,
                }
            )
    return items


def build_month_calendar(
    year: int,
    month: int,
    event_rows: list[dict[str, object]],
) -> dict[str, object]:
    """Build a Monday-first monthly calendar grid mapping local event start dates."""
    cal = calendar.Calendar(firstweekday=0)
    weeks_dates = cal.monthdatescalendar(year, month)

    events_by_day: dict[date, list[dict[str, object]]] = {}
    for row in event_rows:
        event: Event = row["event"]  # type: ignore[assignment]
        local_day = timezone.localtime(event.start_at).date()
        events_by_day.setdefault(local_day, []).append(row)

    weeks: list[list[dict[str, object]]] = []
    today = timezone.localdate()
    for week_dates in weeks_dates:
        week_cells: list[dict[str, object]] = []
        for day in week_dates:
            week_cells.append(
                {
                    "date": day,
                    "in_month": day.month == month,
                    "is_today": day == today,
                    "rows": events_by_day.get(day, []),
                }
            )
        weeks.append(week_cells)

    first_of_month = date(year, month, 1)
    prev_month_date = first_of_month - timedelta(days=1)
    next_month_date = (first_of_month + timedelta(days=32)).replace(day=1)

    return {
        "year": year,
        "month": month,
        "month_name": SWEDISH_MONTHS[month],
        "weekdays": SWEDISH_WEEKDAYS,
        "weeks": weeks,
        "prev_ym": f"{prev_month_date.year:04d}-{prev_month_date.month:02d}",
        "next_ym": f"{next_month_date.year:04d}-{next_month_date.month:02d}",
        "today_ym": f"{today.year:04d}-{today.month:02d}",
    }


def _rfc5545_escape(text: str) -> str:
    """Escape text values according to RFC 5545 §3.3.11."""
    return (
        text.replace("\\", "\\\\")
        .replace("\r\n", "\n")
        .replace("\r", "\n")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\n", "\\n")
    )


def _fold_ical_line(line: str) -> str:
    """Fold lines longer than 75 UTF-8 octets with CRLF + single space per RFC 5545 §3.1."""
    encoded = line.encode("utf-8")
    if len(encoded) <= 75:
        return line

    chunks: list[str] = []
    current = ""
    current_bytes = 0
    limit = 75
    for char in line:
        char_bytes = len(char.encode("utf-8"))
        if current_bytes + char_bytes > limit:
            chunks.append(current)
            current = " " + char
            current_bytes = 1 + char_bytes
        else:
            current += char
            current_bytes += char_bytes
    if current:
        chunks.append(current)
    return "\r\n".join(chunks)


def build_ical_feed(member: Member) -> str:
    """Generate an RFC 5545 .ics calendar feed tailored to the member."""
    now = timezone.now()
    window_start = now - timedelta(days=14)
    window_end = now + timedelta(days=730)

    base_qs = Event.objects.filter(
        end_at__gte=window_start,
        start_at__lte=window_end,
    ).order_by("start_at")
    events = visible_events_for_member(member, base_qs)

    event_ids = [event.pk for event in events]
    rsvp_by_event: dict[int, str] = {}
    slot_by_event: dict[int, str] = {}
    if event_ids:
        regs = (
            Registration.objects.filter(
                member=member,
                reglist__event_id__in=event_ids,
            )
            .exclude(status=RegistrationStatus.PENDING)
            .select_related("reglist")
        )
        for reg in regs:
            if reg.reglist.event_id is not None:
                rsvp_by_event[reg.reglist.event_id] = reg.get_status_display()

        for slot in EventSlot.objects.filter(event_id__in=event_ids, member=member):
            slot_by_event[slot.event_id] = slot.get_voice_part_display()

    lines: list[str] = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//lkss.se//LKSS Internwebb//SV",
        "X-WR-CALNAME:LKSS",
        f"X-WR-CALDESC:{_rfc5545_escape(f'LKSS-kalender för {member.full_name}')}",
    ]

    for event in events:
        uid = f"{event.legacy_id}@lkss.se" if event.legacy_id else f"event-{event.pk}@lkss.se"
        dt_stamp = event.start_at.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")

        description_parts: list[str] = []
        if event.description.strip():
            description_parts.append(event.description.strip())
        if event.signup_mode == SignupMode.EXTERNAL and event.external_signup_url.strip():
            description_parts.append(f"Anmälan: {event.external_signup_url.strip()}")
        if event.pk in slot_by_event:
            description_parts.append(f"Din stämplats: {slot_by_event[event.pk]}")
        elif event.pk in rsvp_by_event:
            description_parts.append(f"Ditt svar: {rsvp_by_event[event.pk]}")
        description = "\n\n".join(description_parts)

        lines.append("BEGIN:VEVENT")
        lines.append(f"UID:{uid}")
        lines.append(f"SEQUENCE:{event.ical_sequence}")
        lines.append(f"DTSTAMP:{dt_stamp}")

        if event.is_all_day:
            start_local = timezone.localtime(event.start_at).date()
            end_local = timezone.localtime(event.end_at).date() + timedelta(days=1)
            lines.append(f"DTSTART;VALUE=DATE:{start_local:%Y%m%d}")
            lines.append(f"DTEND;VALUE=DATE:{end_local:%Y%m%d}")
        else:
            dt_start = event.start_at.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
            dt_end = event.end_at.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
            lines.append(f"DTSTART:{dt_start}")
            lines.append(f"DTEND:{dt_end}")

        lines.append(f"SUMMARY:{_rfc5545_escape(event.title)}")
        if description:
            lines.append(f"DESCRIPTION:{_rfc5545_escape(description)}")
        if event.location.strip():
            lines.append(f"LOCATION:{_rfc5545_escape(event.location.strip())}")
        lines.append("END:VEVENT")

    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold_ical_line(line) for line in lines) + "\r\n"
