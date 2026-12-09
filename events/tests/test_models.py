from datetime import timedelta

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from events.models import (
    Event,
    EventType,
    Registration,
    RegistrationStatus,
    Reglist,
    ReglistTargetGroup,
)
from groups.models import Group, GroupKind, SystemRule
from members.models import VoicePart
from members.tests.test_models import MemberFactory


@pytest.mark.django_db
def test_event_date_constraint_and_reglist_voice_part_summary():
    et = EventType.objects.create(name="Rep", slug="rep")
    now = timezone.now()

    with pytest.raises(IntegrityError), transaction.atomic():
        Event.objects.create(
            title="Ogiltigt rep",
            event_type=et,
            start_at=now,
            end_at=now - timedelta(hours=1),
        )

    event = Event.objects.create(
        title="Tisdagsrep",
        event_type=et,
        start_at=now,
        end_at=now + timedelta(hours=2),
    )

    t1_yes = MemberFactory(voice_part=VoicePart.T1)
    t1_unanswered = MemberFactory(voice_part=VoicePart.T1)
    b2_no = MemberFactory(voice_part=VoicePart.B2)
    b2_maybe = MemberFactory(voice_part=VoicePart.B2)

    koren = Group.objects.create(
        name="Kören",
        slug="koren",
        kind=GroupKind.DERIVED,
        system_rule=SystemRule.KOREN,
    )
    reglist = Reglist.objects.create(event=event, name="Anmälan: Tisdagsrep")
    ReglistTargetGroup.objects.create(reglist=reglist, group=koren, expected=True)

    Registration.objects.create(reglist=reglist, member=t1_yes, status=RegistrationStatus.YES)
    Registration.objects.create(reglist=reglist, member=b2_no, status=RegistrationStatus.NO)
    Registration.objects.create(reglist=reglist, member=b2_maybe, status=RegistrationStatus.MAYBE)

    with pytest.raises(IntegrityError), transaction.atomic():
        Registration.objects.create(reglist=reglist, member=t1_yes, status=RegistrationStatus.NO)

    summary = reglist.voice_part_summary()
    assert summary[VoicePart.T1] == {"yes": 1, "no": 0, "maybe": 0, "unanswered": 1}
    assert summary[VoicePart.B2] == {"yes": 0, "no": 1, "maybe": 1, "unanswered": 0}
    assert t1_unanswered.pk is not None
