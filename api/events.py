from __future__ import annotations

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import URLValidator
from django.db import IntegrityError, transaction
from django.http import HttpRequest
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone
from ninja import Router
from ninja.errors import HttpError

from api.schemas import (
    CalendarPageOut,
    EventDetailOut,
    EventListRowOut,
    EventSlotOut,
    EventUpsertIn,
    GroupOptionOut,
    MessageOut,
    RegistrationRowOut,
    ReglistDetailOut,
    RsvpIn,
    SlotAddIn,
    VoiceSummaryRowOut,
)
from api.serializers import serialize_event_type, serialize_member_brief
from events.models import (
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
from events.services import (
    can_manage_events,
    can_manage_reglist,
    can_view_event,
    member_can_claim_slot,
    snapshot_reglist_invitees,
    visible_events_for_member,
)
from events.views import _build_event_row, _parse_year_month
from groups.models import Group, GroupKind
from groups.services import (
    GroupResolver,
    get_request_resolver,
    resolve_group_member_ids,
    resolve_group_members,
)
from members.models import Member, MembershipStatus, VoicePart, generate_calendar_token

router = Router(tags=["events"])
_EXTERNAL_URL_VALIDATOR = URLValidator(schemes=["http", "https"])


def _serialize_reglist(
    reglist: Reglist,
    user: Member,
    resolver: GroupResolver | None = None,
) -> ReglistDetailOut:
    registrations = list(
        reglist.registrations.select_related("member", "replacing_member").order_by(
            "member__last_name", "member__first_name"
        )
    )
    summary: dict[str, dict[str, int]] = {
        code: {"yes": 0, "no": 0, "maybe": 0, "unanswered": 0}
        for code in (VoicePart.T1, VoicePart.T2, VoicePart.B1, VoicePart.B2, VoicePart.DIR, "other")
    }
    responded_ids: set[int] = set()
    has_snapshotted = False
    pending_expected_members: list[Member] = []

    for reg in registrations:
        vp = reg.voice_part_snapshot or reg.member.voice_part
        bucket_key = vp if vp in summary else "other"
        if reg.expected:
            has_snapshotted = True
        if reg.status == RegistrationStatus.PENDING:
            if reg.expected and reg.member.deceased_date is None:
                pending_expected_members.append(reg.member)
                summary[bucket_key]["unanswered"] += 1
        else:
            responded_ids.add(reg.member_id)
            if reg.status == RegistrationStatus.YES:
                summary[bucket_key]["yes"] += 1
            elif reg.status == RegistrationStatus.MAYBE:
                summary[bucket_key]["maybe"] += 1
            elif reg.status == RegistrationStatus.NO:
                summary[bucket_key]["no"] += 1

    target_groups = list(reglist.target_groups.select_related("group").all())
    expected_targets = [t for t in target_groups if t.expected]
    unanswered_members: list[Member] = []

    if has_snapshotted:
        unanswered_members = pending_expected_members
    else:
        expected_ids: set[int] = set()
        for target in expected_targets:
            expected_ids |= (
                resolver.member_ids(target.group_id)
                if resolver is not None
                else resolve_group_member_ids(target.group)
            )
        unanswered_ids = expected_ids - responded_ids
        if unanswered_ids:
            unanswered_members = list(
                Member.objects.filter(id__in=unanswered_ids, deceased_date__isnull=True).order_by(
                    "last_name", "first_name"
                )
            )
            for m in unanswered_members:
                bucket_key = m.voice_part if m.voice_part in summary else "other"
                summary[bucket_key]["unanswered"] += 1

    voice_rows: list[VoiceSummaryRowOut] = []
    for code, label in [
        (VoicePart.T1, "T1"),
        (VoicePart.T2, "T2"),
        (VoicePart.B1, "B1"),
        (VoicePart.B2, "B2"),
        (VoicePart.DIR, "Dir"),
    ]:
        c = summary[code]
        voice_rows.append(
            VoiceSummaryRowOut(
                code=code,
                label=label,
                yes=c["yes"],
                maybe=c["maybe"],
                no=c["no"],
                unanswered=c["unanswered"],
            )
        )
    if any(summary["other"].values()):
        c = summary["other"]
        voice_rows.append(
            VoiceSummaryRowOut(
                code="other",
                label="Övriga",
                yes=c["yes"],
                maybe=c["maybe"],
                no=c["no"],
                unanswered=c["unanswered"],
            )
        )

    totals = {
        key: sum(getattr(row, key) for row in voice_rows)
        for key in ("yes", "no", "maybe", "unanswered")
    }

    def to_row(reg: Registration) -> RegistrationRowOut:
        return RegistrationRowOut(
            id=reg.pk,
            member=serialize_member_brief(reg.member),  # type: ignore[arg-type]
            status=reg.status,
            status_display=reg.get_status_display(),
            voice_part_snapshot=reg.voice_part_snapshot or reg.member.voice_part,
            replacing_member=serialize_member_brief(reg.replacing_member),
            comment=reg.comment,
            responded_at=reg.responded_at,
        )

    yes_regs = [to_row(r) for r in registrations if r.status == RegistrationStatus.YES]
    maybe_regs = [to_row(r) for r in registrations if r.status == RegistrationStatus.MAYBE]
    no_regs = [to_row(r) for r in registrations if r.status == RegistrationStatus.NO]
    replaced_ids = [
        r.replacing_member_id
        for r in registrations
        if r.status == RegistrationStatus.YES and r.replacing_member_id is not None
    ]

    my_reg_obj = next((r for r in registrations if r.member_id == user.pk), None)

    deadline_passed = bool(reglist.deadline and timezone.now() > reglist.deadline)
    can_manage = can_manage_reglist(user, reglist, resolver=resolver)
    can_rsvp = (not deadline_passed) or can_manage

    return ReglistDetailOut(
        id=reglist.pk,
        name=reglist.name,
        deadline=reglist.deadline,
        comment_label=reglist.comment_label or "Kommentar",
        deadline_passed=deadline_passed,
        can_rsvp=can_rsvp,
        can_manage=can_manage,
        target_group_ids=[t.group_id for t in expected_targets],
        my_registration=to_row(my_reg_obj) if my_reg_obj else None,
        voice_rows=voice_rows,
        totals=totals,
        yes_regs=yes_regs,
        maybe_regs=maybe_regs,
        no_regs=no_regs,
        replaced_ids=replaced_ids,
        unanswered_members=[
            serialize_member_brief(m)
            for m in unanswered_members
            if m is not None  # type: ignore[misc]
        ],
    )


def _serialize_slots(
    event: Event,
    user: Member,
    resolver: GroupResolver | None = None,
) -> list[EventSlotOut]:
    slots = list(
        event.slots.select_related("member", "expected_member").order_by(
            "sort_order", "voice_part", "pk"
        )
    )
    can_admin = can_manage_events(user, resolver=resolver)
    user_has_slot = any(s.member_id == user.pk for s in slots)
    return [
        EventSlotOut(
            id=s.pk,
            voice_part=s.voice_part,
            voice_part_display=s.get_voice_part_display(),
            member=serialize_member_brief(s.member),
            expected_member=serialize_member_brief(s.expected_member),
            is_substitute=s.is_substitute,
            note=s.note,
            can_claim=member_can_claim_slot(user, s, user_has_slot=user_has_slot),
            can_unclaim=(s.member_id == user.pk) or (s.member_id is not None and can_admin),
        )
        for s in slots
    ]


def _serialize_event_detail(
    event: Event,
    user: Member,
    resolver: GroupResolver | None = None,
) -> EventDetailOut:
    reglists = [
        _serialize_reglist(rl, user, resolver=resolver)
        for rl in event.reglists.select_related("admin_group")
        .prefetch_related("target_groups__group")
        .order_by("pk")
    ]
    slots = _serialize_slots(event, user, resolver=resolver)
    audience = list(event.audience_groups.all())
    return EventDetailOut(
        id=event.pk,
        title=event.title,
        description=event.description,
        event_type=serialize_event_type(event.event_type),
        start_at=event.start_at,
        end_at=event.end_at,
        is_all_day=event.is_all_day,
        location=event.location,
        visibility=event.visibility,
        signup_mode=event.signup_mode,
        external_signup_url=event.external_signup_url,
        audience_group_ids=[g.pk for g in audience],
        audience_group_names=[g.name for g in audience],
        tour_group=(
            GroupOptionOut(
                id=event.tour_group.pk,
                name=event.tour_group.name,
                slug=event.tour_group.slug,
                kind=event.tour_group.kind,
            )
            if event.tour_group
            else None
        ),
        reglists=reglists,
        slots=slots,
    )


@router.get("/", response=CalendarPageOut)
def list_events(
    request: HttpRequest,
    tid: str = "kommande",
    typ: str = "",
    forvantade: bool = False,
    obesvarade: bool = False,
    manad: str = "",
) -> CalendarPageOut:
    """List visible events with optional period, category, expected, unanswered, or month."""
    user: Member = request.user  # type: ignore[assignment]
    now = timezone.now()

    if manad:
        year, month = _parse_year_month(manad)
        tz = timezone.get_current_timezone()
        month_start = timezone.make_aware(timezone.datetime(year, month, 1, 0, 0, 0), tz)
        if month == 12:
            next_start = timezone.make_aware(timezone.datetime(year + 1, 1, 1, 0, 0, 0), tz)
        else:
            next_start = timezone.make_aware(timezone.datetime(year, month + 1, 1, 0, 0, 0), tz)
        qs = Event.objects.filter(start_at__gte=month_start, start_at__lt=next_start).order_by(
            "start_at"
        )
    elif tid == "tidigare":
        qs = Event.objects.filter(start_at__lt=now).order_by("-start_at")[:200]
    else:
        qs = Event.objects.filter(start_at__gte=now).order_by("start_at")

    if typ:
        qs = qs.filter(event_type__slug=typ)

    resolver = get_request_resolver(request)
    events = visible_events_for_member(user, qs, resolver=resolver)
    event_ids = [e.pk for e in events]

    reglists_by_event: dict[int, Reglist] = {}
    if event_ids:
        for rl in (
            Reglist.objects.filter(event_id__in=event_ids)
            .prefetch_related("target_groups__group")
            .order_by("pk")
        ):
            if rl.event_id is not None and rl.event_id not in reglists_by_event:
                reglists_by_event[rl.event_id] = rl

    my_regs_by_reglist: dict[int, Registration] = {}
    if reglists_by_event:
        for reg in Registration.objects.filter(
            reglist_id__in=[rl.pk for rl in reglists_by_event.values()],
            member=user,
        ):
            my_regs_by_reglist[reg.reglist_id] = reg

    slots_by_event: dict[int, list[EventSlot]] = {}
    if event_ids:
        for slot in EventSlot.objects.filter(event_id__in=event_ids).order_by("sort_order", "pk"):
            slots_by_event.setdefault(slot.event_id, []).append(slot)

    rows_out: list[EventListRowOut] = []
    for event in events:
        rl = reglists_by_event.get(event.pk)
        my_reg = my_regs_by_reglist.get(rl.pk) if rl else None
        raw = _build_event_row(
            event, user, rl, my_reg, slots_by_event.get(event.pk, []), now, resolver=resolver
        )
        if forvantade and not raw["is_expected"]:
            continue
        if obesvarade and not raw["is_unanswered"]:
            continue

        my_slot: EventSlot | None = raw["my_slot"]  # type: ignore[assignment]
        claimable_slot: EventSlot | None = raw["claimable_slot"]  # type: ignore[assignment]
        rows_out.append(
            EventListRowOut(
                id=event.pk,
                title=event.title,
                event_type=serialize_event_type(event.event_type),
                start_at=event.start_at,
                end_at=event.end_at,
                is_all_day=event.is_all_day,
                location=event.location,
                visibility=event.visibility,
                signup_mode=event.signup_mode,
                external_signup_url=event.external_signup_url,
                reglist_id=rl.pk if rl else None,
                my_rsvp_status=my_reg.status if my_reg else None,
                my_rsvp_label=my_reg.get_status_display() if my_reg else None,
                my_slot_id=my_slot.pk if my_slot else None,
                my_slot_voice_part=my_slot.voice_part if my_slot else None,
                claimable_slot_id=claimable_slot.pk if claimable_slot else None,
                claimable_slot_voice_part=claimable_slot.voice_part if claimable_slot else None,
                slots_filled=int(raw["slots_filled"]),  # type: ignore[arg-type]
                slots_total=int(raw["slots_total"]),  # type: ignore[arg-type]
                is_expected=bool(raw["is_expected"]),
                is_unanswered=bool(raw["is_unanswered"]),
                deadline_passed=bool(raw["deadline_passed"]),
            )
        )

    all_groups = [
        GroupOptionOut(id=g.pk, name=g.name, slug=g.slug, kind=g.kind)
        for g in Group.objects.all().order_by("sort_order", "name")
    ]
    return CalendarPageOut(
        events=rows_out,
        event_types=[serialize_event_type(et) for et in EventType.objects.all()],
        ical_url=request.build_absolute_uri(reverse("ical_feed", args=[user.calendar_token])),
        groups=all_groups,
        tour_groups=[g for g in all_groups if g.kind == GroupKind.TOUR],
        contract_groups=[g for g in all_groups if g.kind == GroupKind.CONTRACT_CHOIR],
    )


@router.get("/{event_id}", response=EventDetailOut)
def get_event_detail(request: HttpRequest, event_id: int) -> EventDetailOut:
    user: Member = request.user  # type: ignore[assignment]
    event = get_object_or_404(
        Event.objects.select_related("event_type", "tour_group").prefetch_related(
            "audience_groups", "reglists"
        ),
        pk=event_id,
    )
    if not can_view_event(user, event):
        raise HttpError(404, "Händelsen hittades inte.")
    return _serialize_event_detail(event, user)


def _apply_event_upsert(event: Event, payload: EventUpsertIn, user: Member, is_new: bool) -> Event:
    if payload.end_at < payload.start_at:
        raise HttpError(400, "Sluttiden måste vara efter starttiden.")
    if payload.visibility == EventVisibility.GROUPS and not payload.audience_group_ids:
        raise HttpError(400, "Välj minst en målgrupp när synlighet är begränsad.")
    if payload.signup_mode not in {
        SignupMode.NONE,
        SignupMode.RSVP,
        SignupMode.SLOTS,
        SignupMode.EXTERNAL,
    }:
        raise HttpError(400, "Ogiltig anmälningsform.")

    external_url = payload.external_signup_url.strip()
    if payload.signup_mode == SignupMode.EXTERNAL:
        if not external_url:
            raise HttpError(400, "Ange en giltig anmälningslänk (http:// eller https://).")
        try:
            _EXTERNAL_URL_VALIDATOR(external_url)
        except DjangoValidationError as exc:
            raise HttpError(400, "Ange en giltig anmälningslänk (http:// eller https://).") from exc
    else:
        external_url = ""

    event_type = get_object_or_404(EventType, pk=payload.event_type_id)
    tour_group = (
        get_object_or_404(Group, pk=payload.tour_group_id) if payload.tour_group_id else None
    )

    if not is_new:
        if any(
            [
                event.title != payload.title.strip(),
                event.start_at != payload.start_at,
                event.end_at != payload.end_at,
                event.location != payload.location.strip(),
                event.external_signup_url != external_url,
            ]
        ):
            event.ical_sequence += 1
    else:
        event.created_by = user

    event.title = payload.title.strip()
    event.event_type = event_type
    event.start_at = payload.start_at
    event.end_at = payload.end_at
    event.is_all_day = payload.is_all_day
    event.location = payload.location.strip()
    event.description = payload.description.strip()
    event.visibility = payload.visibility
    event.tour_group = tour_group
    event.signup_mode = payload.signup_mode
    event.external_signup_url = external_url
    event.save()

    if payload.visibility == EventVisibility.GROUPS:
        event.audience_groups.set(Group.objects.filter(pk__in=payload.audience_group_ids))
    else:
        event.audience_groups.clear()

    primary_reglist = event.reglists.order_by("pk").first()
    if payload.signup_mode == SignupMode.RSVP:
        admin_group = Group.objects.filter(slug="anmalningslisteadm").first()
        comment_label = payload.signup_comment_label.strip() or "Kommentar"
        if primary_reglist is None:
            primary_reglist = Reglist.objects.create(
                event=event,
                name=f"Anmälan: {event.title}",
                deadline=payload.signup_deadline,
                comment_label=comment_label,
                admin_group=admin_group,
            )
        else:
            primary_reglist.name = f"Anmälan: {event.title}"
            primary_reglist.deadline = payload.signup_deadline
            primary_reglist.comment_label = comment_label
            primary_reglist.save(update_fields=["name", "deadline", "comment_label", "updated_at"])

        selected_groups = list(Group.objects.filter(pk__in=payload.signup_target_group_ids))
        selected_ids = {g.pk for g in selected_groups}
        primary_reglist.target_groups.exclude(group_id__in=selected_ids).delete()
        for g in selected_groups:
            ReglistTargetGroup.objects.update_or_create(
                reglist=primary_reglist,
                group=g,
                defaults={"expected": True},
            )
        snapshot_reglist_invitees(primary_reglist, selected_groups)
    elif payload.signup_mode == SignupMode.SLOTS:
        if not event.slots.exists():
            if payload.slots_contract_group_id:
                contract_group = get_object_or_404(Group, pk=payload.slots_contract_group_id)
                order = 10
                for member in resolve_group_members(contract_group):
                    part = (
                        member.voice_part
                        if member.voice_part
                        in {
                            VoicePart.T1,
                            VoicePart.T2,
                            VoicePart.B1,
                            VoicePart.B2,
                            VoicePart.DIR,
                        }
                        else VoicePart.T1
                    )
                    EventSlot.objects.create(
                        event=event,
                        voice_part=part,
                        member=member,
                        expected_member=member,
                        sort_order=order,
                    )
                    order += 10
            else:
                for part, count, base in [
                    (VoicePart.T1, max(0, payload.slots_t1), 10),
                    (VoicePart.T2, max(0, payload.slots_t2), 20),
                    (VoicePart.B1, max(0, payload.slots_b1), 30),
                    (VoicePart.B2, max(0, payload.slots_b2), 40),
                    (VoicePart.DIR, max(0, payload.slots_dir), 50),
                ]:
                    for idx in range(count):
                        EventSlot.objects.create(
                            event=event,
                            voice_part=part,
                            sort_order=base + idx,
                        )
        if primary_reglist is not None and primary_reglist.registrations.count() == 0:
            primary_reglist.delete()
    elif primary_reglist is not None and primary_reglist.registrations.count() == 0:
        primary_reglist.delete()

    return event


@router.post("/", response=EventDetailOut)
def create_event(request: HttpRequest, payload: EventUpsertIn) -> EventDetailOut:
    user: Member = request.user  # type: ignore[assignment]
    if not can_manage_events(user):
        raise HttpError(403, "Du har inte behörighet att skapa händelser.")
    event = _apply_event_upsert(Event(), payload, user, is_new=True)
    return _serialize_event_detail(event, user)


@router.patch("/{event_id}", response=EventDetailOut)
def update_event(request: HttpRequest, event_id: int, payload: EventUpsertIn) -> EventDetailOut:
    user: Member = request.user  # type: ignore[assignment]
    if not can_manage_events(user):
        raise HttpError(403, "Du har inte behörighet att redigera händelser.")
    event = get_object_or_404(Event, pk=event_id)
    updated = _apply_event_upsert(event, payload, user, is_new=False)
    return _serialize_event_detail(updated, user)


@router.delete("/{event_id}", response=MessageOut)
def delete_event(request: HttpRequest, event_id: int) -> MessageOut:
    user: Member = request.user  # type: ignore[assignment]
    if not can_manage_events(user):
        raise HttpError(403, "Du har inte behörighet att ta bort händelser.")
    event = get_object_or_404(Event, pk=event_id)
    event.delete()
    return MessageOut(detail="Händelsen har tagits bort.")


@router.post("/reglists/{reglist_id}/rsvp", response=ReglistDetailOut)
def submit_rsvp(request: HttpRequest, reglist_id: int, payload: RsvpIn) -> ReglistDetailOut:
    user: Member = request.user  # type: ignore[assignment]
    resolver = get_request_resolver(request)
    reglist = get_object_or_404(
        Reglist.objects.select_related("event", "admin_group").prefetch_related(
            "event__audience_groups", "target_groups__group"
        ),
        pk=reglist_id,
    )
    can_admin = can_manage_reglist(user, reglist, resolver=resolver)
    if reglist.event is not None:
        if not can_view_event(user, reglist.event, resolver=resolver):
            raise HttpError(404, "Anmälningslistan hittades inte.")
        if reglist.event.end_at < timezone.now() and not can_admin:
            raise HttpError(403, "Händelsen har redan ägt rum.")
    elif not can_admin:
        raise HttpError(403, "Endast administratörer kan ändra fristående listor.")

    deadline_passed = bool(reglist.deadline and timezone.now() > reglist.deadline)
    if deadline_passed and not can_admin:
        raise HttpError(403, "Sista anmälningsdag har passerat.")

    if payload.status not in {
        RegistrationStatus.YES,
        RegistrationStatus.NO,
        RegistrationStatus.MAYBE,
    }:
        raise HttpError(400, "Ogiltigt svar.")

    Registration.objects.update_or_create(
        reglist=reglist,
        member=user,
        defaults={
            "status": payload.status,
            "comment": payload.comment.strip(),
            "voice_part_snapshot": user.voice_part or "",
        },
    )
    return _serialize_reglist(reglist, user, resolver=resolver)


@router.post("/reglists/{reglist_id}/substitute/{member_id}", response=ReglistDetailOut)
def rsvp_substitute(
    request: HttpRequest,
    reglist_id: int,
    member_id: int,
) -> ReglistDetailOut:
    user: Member = request.user  # type: ignore[assignment]
    resolver = get_request_resolver(request)
    reglist = get_object_or_404(
        Reglist.objects.select_related("event", "admin_group").prefetch_related(
            "event__audience_groups", "target_groups__group"
        ),
        pk=reglist_id,
    )
    can_admin = can_manage_reglist(user, reglist, resolver=resolver)
    if reglist.event is not None:
        if not can_view_event(user, reglist.event, resolver=resolver):
            raise HttpError(404, "Anmälningslistan hittades inte.")
        if reglist.event.end_at < timezone.now() and not can_admin:
            raise HttpError(403, "Händelsen har redan ägt rum.")

    deadline_passed = bool(reglist.deadline and timezone.now() > reglist.deadline)
    if deadline_passed and not can_admin:
        raise HttpError(403, "Sista anmälningsdag har passerat.")

    if user.membership_status != MembershipStatus.ACTIVE and not can_admin:
        raise HttpError(403, "Endast aktiva medlemmar kan hoppa in som ersättare.")

    absent_member = get_object_or_404(Member, pk=member_id)
    if absent_member.pk == user.pk:
        raise HttpError(400, "Du kan inte ersätta dig själv.")

    absent_reg = Registration.objects.filter(
        reglist=reglist,
        member=absent_member,
        status=RegistrationStatus.NO,
    ).first()
    if absent_reg is None:
        raise HttpError(403, "Medlemmen är inte avanmäld på denna lista.")

    if not user.voice_part or user.voice_part != absent_member.voice_part:
        raise HttpError(403, "Du kan bara hoppa in som ersättare i din egen stämma.")

    already_replaced = (
        Registration.objects.filter(
            reglist=reglist,
            replacing_member=absent_member,
            status=RegistrationStatus.YES,
        )
        .exclude(member=user)
        .exists()
    )
    if already_replaced:
        raise HttpError(409, "Medlemmen har redan blivit ersatt av en annan sångare.")

    Registration.objects.update_or_create(
        reglist=reglist,
        member=user,
        defaults={
            "status": RegistrationStatus.YES,
            "replacing_member": absent_member,
            "voice_part_snapshot": user.voice_part or "",
        },
    )
    return _serialize_reglist(reglist, user, resolver=resolver)


@router.post("/slots/{slot_id}/claim", response=list[EventSlotOut])
def claim_slot(request: HttpRequest, slot_id: int) -> list[EventSlotOut]:
    user: Member = request.user  # type: ignore[assignment]
    resolver = get_request_resolver(request)
    slot = get_object_or_404(
        EventSlot.objects.select_related("event").prefetch_related("event__audience_groups"),
        pk=slot_id,
    )
    if not can_view_event(user, slot.event, resolver=resolver):
        raise HttpError(404, "Händelsen hittades inte.")
    if slot.event.end_at < timezone.now() and not can_manage_events(user, resolver=resolver):
        raise HttpError(403, "Händelsen har redan ägt rum.")
    if not member_can_claim_slot(user, slot):
        if user.membership_status != MembershipStatus.ACTIVE:
            raise HttpError(403, "Endast aktiva medlemmar kan ta stämplatser.")
        if slot.voice_part != user.voice_part:
            raise HttpError(
                403,
                f"Du kan bara ta en ledig plats i din egen stämma ({user.voice_part or 'okänd'}).",
            )
        raise HttpError(403, "Platsen är redan tagen eller så har du redan en plats.")

    try:
        with transaction.atomic():
            updated = EventSlot.objects.filter(pk=slot.pk, member__isnull=True).update(
                member=user,
                claimed_at=timezone.now(),
            )
            if updated == 0:
                raise HttpError(409, "Platsen hanns precis tas av någon annan.")
    except IntegrityError as exc:
        raise HttpError(409, "Du har redan en plats på denna händelse.") from exc

    return _serialize_slots(slot.event, user, resolver=resolver)


@router.post("/slots/{slot_id}/unclaim", response=list[EventSlotOut])
def unclaim_slot(request: HttpRequest, slot_id: int) -> list[EventSlotOut]:
    user: Member = request.user  # type: ignore[assignment]
    resolver = get_request_resolver(request)
    slot = get_object_or_404(
        EventSlot.objects.select_related("event").prefetch_related("event__audience_groups"),
        pk=slot_id,
    )
    if not can_view_event(user, slot.event, resolver=resolver):
        raise HttpError(404, "Händelsen hittades inte.")
    can_admin = can_manage_events(user, resolver=resolver)
    if slot.member_id != user.pk and not can_admin:
        raise HttpError(403, "Du kan bara avanmäla dig från din egen plats.")
    if slot.event.end_at < timezone.now() and not can_admin:
        raise HttpError(403, "Händelsen har redan ägt rum.")
    slot.member = None
    slot.claimed_at = None
    slot.save(update_fields=["member", "claimed_at"])
    return _serialize_slots(slot.event, user, resolver=resolver)


@router.post("/{event_id}/slots", response=list[EventSlotOut])
def add_slot(request: HttpRequest, event_id: int, payload: SlotAddIn) -> list[EventSlotOut]:
    user: Member = request.user  # type: ignore[assignment]
    if not can_manage_events(user):
        raise HttpError(403, "Du har inte behörighet att lägga till platser.")
    if payload.voice_part not in {
        VoicePart.T1,
        VoicePart.T2,
        VoicePart.B1,
        VoicePart.B2,
        VoicePart.DIR,
    }:
        raise HttpError(400, "Ogiltig stämma.")
    event = get_object_or_404(Event, pk=event_id)
    EventSlot.objects.create(
        event=event,
        voice_part=payload.voice_part,
        note=payload.note.strip(),
        sort_order=(event.slots.count() + 1) * 10,
    )
    if event.signup_mode != SignupMode.SLOTS:
        event.signup_mode = SignupMode.SLOTS
        event.save(update_fields=["signup_mode"])
    return _serialize_slots(event, user)


@router.delete("/slots/{slot_id}", response=list[EventSlotOut])
def delete_slot(request: HttpRequest, slot_id: int) -> list[EventSlotOut]:
    user: Member = request.user  # type: ignore[assignment]
    if not can_manage_events(user):
        raise HttpError(403, "Du har inte behörighet att ta bort platser.")
    slot = get_object_or_404(EventSlot.objects.select_related("event"), pk=slot_id)
    event = slot.event
    slot.delete()
    return _serialize_slots(event, user)


@router.post("/ical-token/rotate", response=dict[str, str])
def rotate_ical_token(request: HttpRequest) -> dict[str, str]:
    user: Member = request.user  # type: ignore[assignment]
    user.calendar_token = generate_calendar_token()
    user.save(update_fields=["calendar_token"])
    return {
        "ical_url": request.build_absolute_uri(reverse("ical_feed", args=[user.calendar_token]))
    }
