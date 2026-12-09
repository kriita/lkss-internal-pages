from __future__ import annotations

from datetime import UTC, timedelta

from django.db.models import QuerySet
from django.utils import timezone

from events.models import Event, EventVisibility, Registration, Reglist
from groups.services import member_in_group, resolve_group_member_ids
from members.models import Member


def can_manage_events(member: Member) -> bool:
    """Return True if member can create, edit, or delete calendar events."""
    return (
        member.is_superuser
        or member.is_staff
        or member_in_group(member, "kalendarieadministratorer")
    )


def can_manage_reglist(member: Member, reglist: Reglist) -> bool:
    """Return True if member can administer the given reglist (e.g. post-deadline edits)."""
    if member.is_superuser or member.is_staff or member_in_group(member, "anmalningslisteadm"):
        return True
    if reglist.admin_group is not None and member_in_group(member, reglist.admin_group.slug):
        return True
    return False


def can_view_event(member: Member, event: Event) -> bool:
    """Return True if member is allowed to see the given event."""
    if event.visibility == EventVisibility.ALL_MEMBERS or can_manage_events(member):
        return True
    return any(
        member.pk in resolve_group_member_ids(group) for group in event.audience_groups.all()
    )


def visible_events_for_member(
    member: Member,
    queryset: QuerySet[Event] | None = None,
) -> list[Event]:
    """Filter an Event queryset to events visible to the given member."""
    qs = queryset if queryset is not None else Event.objects.all()
    qs = qs.select_related("event_type").prefetch_related("audience_groups")
    return [event for event in qs if can_view_event(member, event)]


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
    if event_ids:
        regs = Registration.objects.filter(
            member=member,
            reglist__event_id__in=event_ids,
        ).select_related("reglist")
        for reg in regs:
            if reg.reglist.event_id is not None:
                rsvp_by_event[reg.reglist.event_id] = reg.get_status_display()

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
        if event.pk in rsvp_by_event:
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
