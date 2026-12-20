from __future__ import annotations

from datetime import date

from django.contrib import messages
from django.contrib.auth.decorators import login_not_required
from django.db import IntegrityError, transaction
from django.http import Http404, HttpRequest, HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from events.forms import AnnouncementForm, EventSlotAddForm, EventWithSignupForm, RsvpForm
from events.models import (
    Announcement,
    Event,
    EventSlot,
    EventType,
    Registration,
    RegistrationStatus,
    Reglist,
    SignupMode,
)
from events.services import (
    SWEDISH_MONTHS,
    build_ical_feed,
    build_month_calendar,
    can_manage_announcements,
    can_manage_events,
    can_manage_reglist,
    can_view_event,
    member_can_claim_slot,
    visible_events_for_member,
)
from groups.services import GroupResolver, resolve_group_member_ids
from members.models import Member, VoicePart, generate_calendar_token


def _build_reglist_context(
    reglist: Reglist,
    user: Member,
    *,
    saved_notice: str = "",
    error_notice: str = "",
) -> dict[str, object]:
    summary = reglist.voice_part_summary()
    voice_rows = [
        {"code": code, "label": label, "counts": summary[code]}
        for code, label in [
            (VoicePart.T1, "T1"),
            (VoicePart.T2, "T2"),
            (VoicePart.B1, "B1"),
            (VoicePart.B2, "B2"),
            (VoicePart.DIR, "Dir"),
        ]
    ]
    if any(summary["other"].values()):
        voice_rows.append({"code": "other", "label": "Övriga", "counts": summary["other"]})

    totals = {
        key: sum(row["counts"][key] for row in voice_rows)
        for key in ("yes", "no", "maybe", "unanswered")
    }

    registrations = list(
        reglist.registrations.select_related("member", "replacing_member").order_by(
            "member__last_name", "member__first_name"
        )
    )
    responded_ids: set[int] = set()
    has_snapshotted = False
    pending_expected_members: list[Member] = []

    for reg in registrations:
        if reg.expected:
            has_snapshotted = True
        if reg.status == RegistrationStatus.PENDING:
            if reg.expected and reg.member.deceased_date is None:
                pending_expected_members.append(reg.member)
        else:
            responded_ids.add(reg.member_id)

    yes_regs = [reg for reg in registrations if reg.status == RegistrationStatus.YES]
    maybe_regs = [reg for reg in registrations if reg.status == RegistrationStatus.MAYBE]
    no_regs = [reg for reg in registrations if reg.status == RegistrationStatus.NO]
    replaced_ids = {reg.replacing_member_id for reg in yes_regs if reg.replacing_member_id}

    my_registration = next((reg for reg in registrations if reg.member_id == user.pk), None)

    if has_snapshotted:
        unanswered_members = pending_expected_members
    else:
        expected_member_ids: set[int] = set()
        for target in reglist.target_groups.filter(expected=True).select_related("group"):
            expected_member_ids |= resolve_group_member_ids(target.group)
        unanswered_ids = expected_member_ids - responded_ids
        unanswered_members = (
            list(
                Member.objects.filter(id__in=unanswered_ids, deceased_date__isnull=True).order_by(
                    "last_name", "first_name"
                )
            )
            if unanswered_ids
            else []
        )

    deadline_passed = bool(reglist.deadline and timezone.now() > reglist.deadline)
    can_rsvp = (not deadline_passed) or can_manage_reglist(user, reglist)

    return {
        "reglist": reglist,
        "voice_rows": voice_rows,
        "totals": totals,
        "yes_regs": yes_regs,
        "maybe_regs": maybe_regs,
        "no_regs": no_regs,
        "replaced_ids": replaced_ids,
        "unanswered_members": unanswered_members,
        "my_registration": my_registration,
        "deadline_passed": deadline_passed,
        "can_rsvp": can_rsvp,
        "can_manage_reglist": can_manage_reglist(user, reglist),
        "saved_notice": saved_notice,
        "error_notice": error_notice,
    }


def _build_slots_context(
    event: Event,
    user: Member,
    *,
    saved_notice: str = "",
    error_notice: str = "",
) -> dict[str, object]:
    slots = list(
        event.slots.select_related("member", "expected_member").order_by(
            "sort_order", "voice_part", "pk"
        )
    )
    my_slot = next((s for s in slots if s.member_id == user.pk), None)
    slot_rows = []
    for slot in slots:
        can_claim = member_can_claim_slot(user, slot)
        can_unclaim = slot.member_id == user.pk or (
            slot.member_id is not None and can_manage_events(user)
        )
        slot_rows.append(
            {
                "slot": slot,
                "can_claim": can_claim,
                "can_unclaim": can_unclaim,
            }
        )

    return {
        "event": event,
        "slot_rows": slot_rows,
        "my_slot": my_slot,
        "total_slots": len(slots),
        "filled_slots": sum(1 for s in slots if s.member_id is not None),
        "can_manage_events": can_manage_events(user),
        "slot_add_form": EventSlotAddForm(),
        "saved_notice": saved_notice,
        "error_notice": error_notice,
    }


def _build_event_row(
    event: Event,
    user: Member,
    reglist: Reglist | None,
    my_reg: Registration | None,
    event_slots: list[EventSlot],
    now: object,
    resolver: GroupResolver | None = None,
) -> dict[str, object]:
    my_slot = next((s for s in event_slots if s.member_id == user.pk), None)
    claimable_slot = (
        next(
            (
                s
                for s in event_slots
                if s.member_id is None and user.voice_part and s.voice_part == user.voice_part
            ),
            None,
        )
        if my_slot is None
        else None
    )

    is_expected = False
    is_unanswered = False
    deadline_passed = False

    if reglist is not None:
        deadline_passed = bool(reglist.deadline and now > reglist.deadline)  # type: ignore[operator]
        if my_reg is not None:
            is_expected = my_reg.expected or my_reg.status == RegistrationStatus.YES
            is_unanswered = my_reg.expected and my_reg.status == RegistrationStatus.PENDING
        else:
            expected_targets = [t for t in reglist.target_groups.all() if t.expected]
            if expected_targets:
                # Legacy fallback before snapshotting (uses prefetched target_groups + resolver)
                for target in expected_targets:
                    target_ids = (
                        resolver.member_ids(target.group_id)
                        if resolver is not None
                        else resolve_group_member_ids(target.group)
                    )
                    if user.pk in target_ids:
                        is_expected = True
                        is_unanswered = True
                        break

    if event.signup_mode == SignupMode.SLOTS:
        if my_slot is not None:
            is_expected = True
        elif claimable_slot is not None:
            is_unanswered = True

    return {
        "event": event,
        "reglist": reglist,
        "my_reg": my_reg,
        "my_slot": my_slot,
        "claimable_slot": claimable_slot,
        "slots_filled": sum(1 for s in event_slots if s.member_id is not None),
        "slots_total": len(event_slots),
        "is_expected": is_expected,
        "is_unanswered": is_unanswered,
        "deadline_passed": deadline_passed,
    }


def _group_rows_by_month_and_week(event_rows: list[dict[str, object]]) -> list[dict[str, object]]:
    """Group ordered event rows by Month -> ISO Week (inspired by VVP FutureEvents)."""
    months: list[dict[str, object]] = []
    month_map: dict[tuple[int, int], dict[str, object]] = {}

    for row in event_rows:
        event: Event = row["event"]  # type: ignore[assignment]
        local_dt = timezone.localtime(event.start_at)
        ym_key = (local_dt.year, local_dt.month)
        if ym_key not in month_map:
            month_bucket: dict[str, object] = {
                "label": f"{SWEDISH_MONTHS[local_dt.month]} {local_dt.year}",
                "weeks": [],
                "_week_map": {},
            }
            month_map[ym_key] = month_bucket
            months.append(month_bucket)
        else:
            month_bucket = month_map[ym_key]

        iso_year, iso_week, _ = local_dt.isocalendar()
        week_key = (iso_year, iso_week)
        week_map: dict[tuple[int, int], dict[str, object]] = month_bucket["_week_map"]  # type: ignore[assignment]
        if week_key not in week_map:
            week_bucket: dict[str, object] = {
                "label": f"Vecka {iso_week}",
                "rows": [],
            }
            week_map[week_key] = week_bucket
            month_bucket["weeks"].append(week_bucket)  # type: ignore[attr-defined]
        week_map[week_key]["rows"].append(row)  # type: ignore[attr-defined]

    return months


def _parse_year_month(raw_ym: str) -> tuple[int, int]:
    today = timezone.localdate()
    if raw_ym and "-" in raw_ym:
        parts = raw_ym.split("-", 1)
        try:
            year = int(parts[0])
            month = int(parts[1])
            if 1 <= month <= 12 and 2000 <= year <= 2100:
                return year, month
        except ValueError:
            pass
    return today.year, today.month


def event_list_view(request: HttpRequest) -> HttpResponse:
    """Kalendarium listing upcoming or past events with VVP-style filters and month grid."""
    period = request.GET.get("tid", "kommande").strip()
    type_slug = request.GET.get("typ", "").strip()
    only_expected = request.GET.get("forvantade", "") == "1"
    only_unanswered = request.GET.get("obesvarade", "") == "1"
    view_mode = request.GET.get("vy", "lista").strip()
    if view_mode not in {"lista", "manad"}:
        view_mode = "lista"

    year, month = _parse_year_month(request.GET.get("manad", "").strip())
    now = timezone.now()

    if view_mode == "manad":
        month_start = timezone.make_aware(
            timezone.datetime(year, month, 1, 0, 0, 0),
            timezone.get_current_timezone(),
        )
        if month == 12:
            next_month_start = timezone.make_aware(
                timezone.datetime(year + 1, 1, 1, 0, 0, 0),
                timezone.get_current_timezone(),
            )
        else:
            next_month_start = timezone.make_aware(
                timezone.datetime(year, month + 1, 1, 0, 0, 0),
                timezone.get_current_timezone(),
            )
        qs = Event.objects.filter(
            start_at__gte=month_start,
            start_at__lt=next_month_start,
        ).order_by("start_at")
    elif period == "tidigare":
        qs = Event.objects.filter(start_at__lt=now).order_by("-start_at")
    else:
        period = "kommande"
        qs = Event.objects.filter(start_at__gte=now).order_by("start_at")

    if type_slug:
        qs = qs.filter(event_type__slug=type_slug)

    events = visible_events_for_member(request.user, qs)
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
        reglist_ids = [rl.pk for rl in reglists_by_event.values()]
        for reg in Registration.objects.filter(
            reglist_id__in=reglist_ids,
            member=request.user,
        ):
            my_regs_by_reglist[reg.reglist_id] = reg

    slots_by_event: dict[int, list[EventSlot]] = {}
    if event_ids:
        for slot in EventSlot.objects.filter(event_id__in=event_ids).order_by("sort_order", "pk"):
            slots_by_event.setdefault(slot.event_id, []).append(slot)

    event_rows = []
    for event in events:
        rl = reglists_by_event.get(event.pk)
        my_reg = my_regs_by_reglist.get(rl.pk) if rl else None
        row = _build_event_row(
            event,
            request.user,
            rl,
            my_reg,
            slots_by_event.get(event.pk, []),
            now,
        )
        if only_expected and not row["is_expected"]:
            continue
        if only_unanswered and not row["is_unanswered"]:
            continue
        event_rows.append(row)

    ical_url = request.build_absolute_uri(
        reverse("events:ical_feed", args=[request.user.calendar_token])
    )

    month_calendar = build_month_calendar(year, month, event_rows) if view_mode == "manad" else None
    grouped_months = _group_rows_by_month_and_week(event_rows) if view_mode == "lista" else []

    context = {
        "event_rows": event_rows,
        "grouped_months": grouped_months,
        "month_calendar": month_calendar,
        "period": period,
        "type_slug": type_slug,
        "only_expected": only_expected,
        "only_unanswered": only_unanswered,
        "view_mode": view_mode,
        "current_ym": f"{year:04d}-{month:02d}",
        "event_types": EventType.objects.all(),
        "can_manage_events": can_manage_events(request.user),
        "ical_url": ical_url,
    }
    if request.htmx:
        if view_mode == "manad":
            return render(request, "events/partials/event_month.html", context)
        return render(request, "events/partials/event_list.html", context)
    return render(request, "events/list.html", context)


def event_detail_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Detailed view of a single Event and its attached Reglists or EventSlots."""
    event = get_object_or_404(
        Event.objects.select_related("event_type", "created_by", "tour_group").prefetch_related(
            "audience_groups", "reglists"
        ),
        pk=pk,
    )
    if not can_view_event(request.user, event):
        raise Http404("Händelsen hittades inte.")

    reglist_contexts = [
        _build_reglist_context(rl, request.user) for rl in event.reglists.order_by("pk")
    ]
    slots_context = (
        _build_slots_context(event, request.user)
        if event.signup_mode == SignupMode.SLOTS or event.slots.exists()
        else None
    )
    context = {
        "event": event,
        "reglist_contexts": reglist_contexts,
        "slots_context": slots_context,
        "can_manage_events": can_manage_events(request.user),
    }
    return render(request, "events/detail.html", context)


@require_POST
def rsvp_view(request: HttpRequest, reglist_pk: int) -> HttpResponse:
    """Save or update the logged-in member's RSVP on a Reglist."""
    reglist = get_object_or_404(
        Reglist.objects.select_related("event", "event__event_type", "admin_group"),
        pk=reglist_pk,
    )
    if reglist.event is not None and not can_view_event(request.user, reglist.event):
        raise Http404("Anmälningslistan hittades inte.")

    ctx_mode = request.GET.get("ctx", "").strip()
    deadline_passed = bool(reglist.deadline and timezone.now() > reglist.deadline)
    if deadline_passed and not can_manage_reglist(request.user, reglist):
        if request.htmx:
            ctx = _build_reglist_context(
                reglist,
                request.user,
                error_notice="Sista anmälningsdag har passerat.",
            )
            return render(request, "events/partials/reglist_card.html", ctx, status=403)
        return HttpResponseForbidden("Sista anmälningsdag har passerat.")

    form = RsvpForm(request.POST)
    if not form.is_valid():
        if request.htmx:
            ctx = _build_reglist_context(
                reglist,
                request.user,
                error_notice="Ogiltigt svar. Försök igen.",
            )
            return render(request, "events/partials/reglist_card.html", ctx, status=400)
        messages.error(request, "Ogiltigt svar.")
        if reglist.event_id is not None:
            return redirect("events:detail", pk=reglist.event_id)
        return redirect("events:list")

    reg, _ = Registration.objects.update_or_create(
        reglist=reglist,
        member=request.user,
        defaults={
            "status": form.cleaned_data["status"],
            "comment": form.cleaned_data["comment"].strip(),
            "voice_part_snapshot": request.user.voice_part or "",
        },
    )

    if request.htmx:
        if ctx_mode == "home_pending":
            return render(
                request,
                "events/partials/home_quick_done.html",
                {"title": reglist.event.title if reglist.event else reglist.name, "reg": reg},
            )
        if ctx_mode == "list_row" and reglist.event is not None:
            row = _build_event_row(
                reglist.event,
                request.user,
                reglist,
                reg,
                [],
                timezone.now(),
            )
            return render(
                request,
                "events/partials/event_row.html",
                {"row": row, "can_manage_events": can_manage_events(request.user)},
            )
        ctx = _build_reglist_context(
            reglist,
            request.user,
            saved_notice="Ditt svar är sparat.",
        )
        return render(request, "events/partials/reglist_card.html", ctx)

    messages.success(request, "Ditt svar är sparat.")
    if reglist.event_id is not None:
        return redirect("events:detail", pk=reglist.event_id)
    return redirect("events:list")


@require_POST
def rsvp_substitute_view(request: HttpRequest, reglist_pk: int, member_pk: int) -> HttpResponse:
    """Allow a same-voice member to step in as a substitute for a declined member."""
    reglist = get_object_or_404(Reglist.objects.select_related("event"), pk=reglist_pk)
    if reglist.event is not None and not can_view_event(request.user, reglist.event):
        raise Http404("Anmälningslistan hittades inte.")

    absent_member = get_object_or_404(Member, pk=member_pk)
    absent_reg = Registration.objects.filter(
        reglist=reglist,
        member=absent_member,
        status=RegistrationStatus.NO,
    ).first()
    if absent_reg is None:
        return HttpResponseForbidden("Medlemmen är inte avanmäld på denna lista.")

    if not request.user.voice_part or request.user.voice_part != absent_member.voice_part:
        if request.htmx:
            ctx = _build_reglist_context(
                reglist,
                request.user,
                error_notice="Du kan bara hoppa in som ersättare i din egen stämma.",
            )
            return render(request, "events/partials/reglist_card.html", ctx, status=403)
        return HttpResponseForbidden("Du kan bara hoppa in i din egen stämma.")

    Registration.objects.update_or_create(
        reglist=reglist,
        member=request.user,
        defaults={
            "status": RegistrationStatus.YES,
            "replacing_member": absent_member,
            "voice_part_snapshot": request.user.voice_part or "",
        },
    )

    if request.htmx:
        ctx = _build_reglist_context(
            reglist,
            request.user,
            saved_notice=f"Du har hoppat in som ersättare för {absent_member.first_name}.",
        )
        return render(request, "events/partials/reglist_card.html", ctx)

    messages.success(request, f"Du har anmält dig som ersättare för {absent_member.first_name}.")
    if reglist.event_id is not None:
        return redirect("events:detail", pk=reglist.event_id)
    return redirect("events:list")


@require_POST
def slot_claim_view(request: HttpRequest, slot_pk: int) -> HttpResponse:
    """Claim an open EventSlot (enforcing strict own-voice-part matching)."""
    slot = get_object_or_404(
        EventSlot.objects.select_related("event", "event__event_type"),
        pk=slot_pk,
    )
    if not can_view_event(request.user, slot.event):
        raise Http404("Händelsen hittades inte.")

    ctx_mode = request.GET.get("ctx", "").strip()
    if not member_can_claim_slot(request.user, slot):
        voice_label = request.user.voice_part or "okänd"
        error_msg = (
            f"Du kan bara ta en ledig plats i din egen stämma ({voice_label})."
            if slot.voice_part != request.user.voice_part
            else "Platsen är redan tagen eller så har du redan en plats på denna händelse."
        )
        if request.htmx:
            ctx = _build_slots_context(slot.event, request.user, error_notice=error_msg)
            return render(request, "events/partials/slots_card.html", ctx, status=403)
        return HttpResponseForbidden(error_msg)

    try:
        with transaction.atomic():
            slot.member = request.user
            slot.claimed_at = timezone.now()
            slot.save(update_fields=["member", "claimed_at"])
    except IntegrityError:
        if request.htmx:
            ctx = _build_slots_context(
                slot.event,
                request.user,
                error_notice="Du har redan en plats på denna händelse.",
            )
            return render(request, "events/partials/slots_card.html", ctx, status=409)
        messages.error(request, "Du har redan en plats på denna händelse.")
        return redirect("events:detail", pk=slot.event_id)

    if request.htmx:
        if ctx_mode == "home_slot":
            return render(
                request,
                "events/partials/home_quick_done.html",
                {
                    "title": slot.event.title,
                    "status_label": f"Anmäld ({slot.get_voice_part_display()})",
                },
            )
        if ctx_mode == "list_row":
            event_slots = list(slot.event.slots.order_by("sort_order", "pk"))
            row = _build_event_row(
                slot.event,
                request.user,
                None,
                None,
                event_slots,
                timezone.now(),
            )
            return render(
                request,
                "events/partials/event_row.html",
                {"row": row, "can_manage_events": can_manage_events(request.user)},
            )
        ctx = _build_slots_context(
            slot.event,
            request.user,
            saved_notice=f"Du är nu anmäld på {slot.get_voice_part_display()}.",
        )
        return render(request, "events/partials/slots_card.html", ctx)

    messages.success(request, f"Du är nu anmäld på {slot.get_voice_part_display()}.")
    return redirect("events:detail", pk=slot.event_id)


@require_POST
def slot_unclaim_view(request: HttpRequest, slot_pk: int) -> HttpResponse:
    """Release a claimed EventSlot (holder or calendar admin)."""
    slot = get_object_or_404(
        EventSlot.objects.select_related("event", "event__event_type"),
        pk=slot_pk,
    )
    if not can_view_event(request.user, slot.event):
        raise Http404("Händelsen hittades inte.")

    if slot.member_id != request.user.pk and not can_manage_events(request.user):
        return HttpResponseForbidden("Du kan bara avanmäla dig från din egen plats.")

    ctx_mode = request.GET.get("ctx", "").strip()
    slot.member = None
    slot.claimed_at = None
    slot.save(update_fields=["member", "claimed_at"])

    if request.htmx:
        if ctx_mode == "list_row":
            event_slots = list(slot.event.slots.order_by("sort_order", "pk"))
            row = _build_event_row(
                slot.event,
                request.user,
                None,
                None,
                event_slots,
                timezone.now(),
            )
            return render(
                request,
                "events/partials/event_row.html",
                {"row": row, "can_manage_events": can_manage_events(request.user)},
            )
        ctx = _build_slots_context(
            slot.event,
            request.user,
            saved_notice="Platsen har avanmälts och är nu ledig.",
        )
        return render(request, "events/partials/slots_card.html", ctx)

    messages.success(request, "Platsen har avanmälts.")
    return redirect("events:detail", pk=slot.event_id)


@require_POST
def slot_add_view(request: HttpRequest, event_pk: int) -> HttpResponse:
    """Add a new EventSlot to an event (calendar admin only)."""
    if not can_manage_events(request.user):
        return HttpResponseForbidden("Du har inte behörighet att lägga till platser.")

    event = get_object_or_404(Event, pk=event_pk)
    form = EventSlotAddForm(request.POST)
    if form.is_valid():
        next_order = (event.slots.count() + 1) * 10
        EventSlot.objects.create(
            event=event,
            voice_part=form.cleaned_data["voice_part"],
            note=form.cleaned_data["note"].strip(),
            sort_order=next_order,
        )
        if event.signup_mode != SignupMode.SLOTS:
            event.signup_mode = SignupMode.SLOTS
            event.save(update_fields=["signup_mode"])

    if request.htmx:
        ctx = _build_slots_context(event, request.user, saved_notice="Ny stämplats tillagd.")
        return render(request, "events/partials/slots_card.html", ctx)
    return redirect("events:detail", pk=event.pk)


@require_POST
def slot_delete_view(request: HttpRequest, slot_pk: int) -> HttpResponse:
    """Delete an EventSlot (calendar admin only)."""
    if not can_manage_events(request.user):
        return HttpResponseForbidden("Du har inte behörighet att ta bort platser.")

    slot = get_object_or_404(EventSlot.objects.select_related("event"), pk=slot_pk)
    event = slot.event
    slot.delete()

    if request.htmx:
        ctx = _build_slots_context(event, request.user, saved_notice="Stämplatsen togs bort.")
        return render(request, "events/partials/slots_card.html", ctx)
    return redirect("events:detail", pk=event.pk)


def event_create_view(request: HttpRequest) -> HttpResponse:
    """Create a new calendar Event (and optional bundled Reglist or EventSlots)."""
    if not can_manage_events(request.user):
        return HttpResponseForbidden("Du har inte behörighet att skapa händelser.")

    form = EventWithSignupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        event = form.save_with_reglist(request.user)
        messages.success(request, "Händelsen har skapats.")
        return redirect("events:detail", pk=event.pk)

    return render(
        request,
        "events/event_form.html",
        {"form": form, "is_edit": False},
    )


def event_edit_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Edit an existing Event and its bundled primary Reglist."""
    if not can_manage_events(request.user):
        return HttpResponseForbidden("Du har inte behörighet att redigera händelser.")

    event = get_object_or_404(Event, pk=pk)
    form = EventWithSignupForm(request.POST or None, instance=event)
    if request.method == "POST" and form.is_valid():
        updated = form.save_with_reglist(request.user)
        messages.success(request, "Händelsen har uppdaterats.")
        return redirect("events:detail", pk=updated.pk)

    return render(
        request,
        "events/event_form.html",
        {"form": form, "event": event, "is_edit": True},
    )


@require_POST
def event_delete_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Delete an Event (Kalendarieadministratörer / staff only)."""
    if not can_manage_events(request.user):
        return HttpResponseForbidden("Du har inte behörighet att ta bort händelser.")

    event = get_object_or_404(Event, pk=pk)
    event.delete()
    messages.success(request, "Händelsen har tagits bort.")
    return redirect("events:list")


def announcement_create_view(request: HttpRequest) -> HttpResponse:
    """Create a new bulletin-board Announcement on the Startsida."""
    if not can_manage_announcements(request.user):
        return HttpResponseForbidden("Du har inte behörighet att skapa anslag.")

    form = AnnouncementForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        announcement = form.save(commit=False)
        announcement.author = request.user
        announcement.save()
        messages.success(request, "Anslaget har publicerats.")
        return redirect("home")

    return render(
        request,
        "events/announcement_form.html",
        {"form": form, "is_edit": False},
    )


def announcement_edit_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Edit an existing bulletin-board Announcement."""
    if not can_manage_announcements(request.user):
        return HttpResponseForbidden("Du har inte behörighet att redigera anslag.")

    announcement = get_object_or_404(Announcement, pk=pk)
    form = AnnouncementForm(request.POST or None, instance=announcement)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Anslaget har uppdaterats.")
        return redirect("home")

    return render(
        request,
        "events/announcement_form.html",
        {"form": form, "announcement": announcement, "is_edit": True},
    )


@require_POST
def announcement_delete_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Delete a bulletin-board Announcement."""
    if not can_manage_announcements(request.user):
        return HttpResponseForbidden("Du har inte behörighet att ta bort anslag.")

    announcement = get_object_or_404(Announcement, pk=pk)
    announcement.delete()
    messages.success(request, "Anslaget har tagits bort.")
    return redirect("home")


@require_POST
def regenerate_calendar_token_view(request: HttpRequest) -> HttpResponse:
    """Rotate the logged-in member's .ics calendar subscription token."""
    request.user.calendar_token = generate_calendar_token()
    request.user.save(update_fields=["calendar_token"])
    messages.success(request, "En ny kalenderlänk har genererats.")
    return redirect("events:list")


def _ical_response(member: Member) -> HttpResponse:
    payload = build_ical_feed(member)
    response = HttpResponse(payload, content_type="text/calendar; charset=utf-8")
    response["Content-Disposition"] = 'inline; filename="lkss.ics"'
    return response


@login_not_required
def ical_feed_view(request: HttpRequest, token: str) -> HttpResponse:
    """Per-user token-authenticated RFC 5545 .ics calendar feed."""
    member = Member.objects.filter(
        calendar_token=token,
        is_active=True,
        deceased_date__isnull=True,
    ).first()
    if member is None:
        raise Http404("Kalenderflöde hittades inte.")
    return _ical_response(member)


@login_not_required
def legacy_ical_feed_view(request: HttpRequest, legacy_id: int, token: str) -> HttpResponse:
    """Legacy icalendar.php/<user_id>/<token>/lkss.ics URL compatibility."""
    member = Member.objects.filter(
        legacy_id=legacy_id,
        calendar_token=token,
        is_active=True,
        deceased_date__isnull=True,
    ).first()
    if member is None:
        raise Http404("Kalenderflöde hittades inte.")
    return _ical_response(member)


def export_single_reglist_csv_view(request: HttpRequest, reglist_id: int) -> HttpResponse:
    """Download UTF-8 BOM CSV for a single Reglist (for reglist/event admins)."""
    from django.contrib import admin as django_admin

    from events.admin import ReglistAdmin, export_reglist_csv

    reglist = get_object_or_404(Reglist, pk=reglist_id)
    user: Member = request.user  # type: ignore[assignment]
    if not (can_manage_reglist(user, reglist) or can_manage_events(user)):
        return HttpResponseForbidden("Du har inte behörighet att exportera anmälningslistan.")

    rl_admin = ReglistAdmin(Reglist, django_admin.site)
    return export_reglist_csv(rl_admin, request, Reglist.objects.filter(pk=reglist.pk))


# Keep date import used for type hints / future extensions
_ = date
