from __future__ import annotations

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from events.models import Event, EventType, EventVisibility
from groups.models import Group, GroupKind, GroupMembership
from members.models import VoicePart
from members.tests.factories import MemberFactory


@pytest.mark.django_db
def test_ical_feed_legacy_url_and_token_rotation(client):
    member = MemberFactory(voice_part=VoicePart.T1, legacy_id=777)
    other = MemberFactory(voice_part=VoicePart.B1)
    hidden_group = Group.objects.create(
        name="Hemlig grupp",
        slug="hemlig-grupp",
        kind=GroupKind.MANUAL,
    )
    GroupMembership.objects.create(group=hidden_group, member=other)

    et = EventType.objects.create(name="Rep", slug="rep")
    now = timezone.now()
    visible_ev = Event.objects.create(
        title="Öppet rep",
        event_type=et,
        start_at=now + timedelta(days=2),
        end_at=now + timedelta(days=2, hours=2),
        visibility=EventVisibility.ALL_MEMBERS,
    )
    secret_ev = Event.objects.create(
        title="Hemligt möte",
        event_type=et,
        start_at=now + timedelta(days=3),
        end_at=now + timedelta(days=3, hours=1),
        visibility=EventVisibility.GROUPS,
    )
    secret_ev.audience_groups.add(hidden_group)

    old_token = member.calendar_token
    feed_url = reverse("ical_feed", args=[old_token])
    res = client.get(feed_url)
    assert res.status_code == 200
    assert res["Content-Type"].startswith("text/calendar")
    ics = res.content.decode("utf-8")
    assert visible_ev.title in ics
    assert secret_ev.title not in ics

    legacy_url = reverse("legacy_ical_feed", args=[777, old_token])
    assert client.get(legacy_url).status_code == 200

    # Rotate token via API -> old token returns 404, new token works
    client.force_login(member)
    rot_res = client.post("/api/events/ical-token/rotate")
    assert rot_res.status_code == 200
    member.refresh_from_db()
    assert member.calendar_token != old_token
    assert client.get(feed_url).status_code == 404
    assert client.get(reverse("ical_feed", args=[member.calendar_token])).status_code == 200
