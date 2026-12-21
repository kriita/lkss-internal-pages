from __future__ import annotations

from django.http import HttpRequest
from django.utils import timezone
from ninja import Router

from api.schemas import (
    HomeEventRowOut,
    HomeOut,
    OpenSlotSjungningOut,
    PendingSignupOut,
)
from api.serializers import serialize_announcement, serialize_event_type
from events.models import Announcement, Event, EventSlot, Registration, RegistrationStatus
from events.services import (
    open_slot_sjungningar_for_member,
    pending_signups_for_member,
    visible_events_for_member,
)
from groups.services import get_request_resolver
from members.models import Member

router = Router(tags=["home"])


@router.get("/", response=HomeOut)
def get_home(request: HttpRequest) -> HomeOut:
    """Return Startsida data: pending signups, open slot sjungningar, upcoming events, posts."""
    user: Member = request.user  # type: ignore[assignment]
    resolver = get_request_resolver(request)
    now = timezone.now()

    pending_raw = pending_signups_for_member(user, resolver=resolver)
    pending_out = [
        PendingSignupOut(
            event_id=item["event"].pk,  # type: ignore[attr-defined]
            event_title=item["event"].title,  # type: ignore[attr-defined]
            event_type=serialize_event_type(item["event"].event_type),  # type: ignore[attr-defined]
            start_at=item["event"].start_at,  # type: ignore[attr-defined]
            reglist_id=item["reglist"].pk,  # type: ignore[attr-defined]
            deadline=item["deadline"],  # type: ignore[arg-type]
            deadline_passed=bool(item["deadline_passed"]),
        )
        for item in pending_raw
    ]

    open_slots_raw = open_slot_sjungningar_for_member(user, resolver=resolver)
    open_slots_out = [
        OpenSlotSjungningOut(
            event_id=item["event"].pk,  # type: ignore[attr-defined]
            event_title=item["event"].title,  # type: ignore[attr-defined]
            event_type=serialize_event_type(item["event"].event_type),  # type: ignore[attr-defined]
            start_at=item["event"].start_at,  # type: ignore[attr-defined]
            location=item["event"].location,  # type: ignore[attr-defined]
            open_slot_id=item["open_slot"].pk,  # type: ignore[attr-defined]
            voice_part=item["open_slot"].voice_part,  # type: ignore[attr-defined]
            open_count=int(item["open_count"]),  # type: ignore[arg-type]
        )
        for item in open_slots_raw
    ]

    candidates = Event.objects.filter(start_at__gte=now).order_by("start_at")[:60]
    visible_events = visible_events_for_member(user, candidates, resolver=resolver)[:6]
    visible_ids = [e.pk for e in visible_events]

    expected_event_ids: set[int] = set()
    my_status_by_event: dict[int, tuple[str, str]] = {}
    if visible_ids:
        for reg in Registration.objects.filter(
            member=user,
            reglist__event_id__in=visible_ids,
        ).select_related("reglist"):
            if reg.reglist.event_id is not None:
                if reg.expected or reg.status == RegistrationStatus.YES:
                    expected_event_ids.add(reg.reglist.event_id)
                my_status_by_event[reg.reglist.event_id] = (
                    reg.status,
                    reg.get_status_display(),
                )
        for slot in EventSlot.objects.filter(event_id__in=visible_ids, member=user):
            expected_event_ids.add(slot.event_id)
            my_status_by_event[slot.event_id] = ("slot", f"Plats {slot.get_voice_part_display()}")

    upcoming_out = [
        HomeEventRowOut(
            id=event.pk,
            title=event.title,
            event_type=serialize_event_type(event.event_type),
            start_at=event.start_at,
            end_at=event.end_at,
            is_all_day=event.is_all_day,
            location=event.location,
            is_expected=event.pk in expected_event_ids,
            status_code=my_status_by_event.get(event.pk, ("", ""))[0],
            status_label=my_status_by_event.get(event.pk, ("", ""))[1],
            external_signup_url=event.external_signup_url,
        )
        for event in visible_events
    ]

    announcements_out = [
        serialize_announcement(post) for post in Announcement.objects.select_related("author")[:15]
    ]

    return HomeOut(
        pending_signups=pending_out,
        open_slot_sjungningar=open_slots_out,
        upcoming_events=upcoming_out,
        announcements=announcements_out,
    )
