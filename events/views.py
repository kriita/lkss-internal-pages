from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.decorators import login_not_required
from django.http import Http404, HttpRequest, HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from events.forms import EventWithSignupForm, RsvpForm
from events.models import Event, EventType, Registration, RegistrationStatus, Reglist
from events.services import (
    build_ical_feed,
    can_manage_events,
    can_manage_reglist,
    can_view_event,
    visible_events_for_member,
)
from groups.services import resolve_group_member_ids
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
        reglist.registrations.select_related("member").order_by(
            "member__last_name", "member__first_name"
        )
    )
    responded_ids = {reg.member_id for reg in registrations}

    yes_regs = [reg for reg in registrations if reg.status == RegistrationStatus.YES]
    maybe_regs = [reg for reg in registrations if reg.status == RegistrationStatus.MAYBE]
    no_regs = [reg for reg in registrations if reg.status == RegistrationStatus.NO]
    my_registration = next((reg for reg in registrations if reg.member_id == user.pk), None)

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
        "unanswered_members": unanswered_members,
        "my_registration": my_registration,
        "deadline_passed": deadline_passed,
        "can_rsvp": can_rsvp,
        "can_manage_reglist": can_manage_reglist(user, reglist),
        "saved_notice": saved_notice,
        "error_notice": error_notice,
    }


def event_list_view(request: HttpRequest) -> HttpResponse:
    """Kalendarium listing upcoming or past events with HTMX filtering."""
    period = request.GET.get("tid", "kommande").strip()
    type_slug = request.GET.get("typ", "").strip()
    now = timezone.now()

    if period == "tidigare":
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
        for rl in Reglist.objects.filter(event_id__in=event_ids).order_by("pk"):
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

    event_rows = []
    for event in events:
        rl = reglists_by_event.get(event.pk)
        my_reg = my_regs_by_reglist.get(rl.pk) if rl else None
        event_rows.append(
            {
                "event": event,
                "reglist": rl,
                "my_reg": my_reg,
            }
        )

    ical_url = request.build_absolute_uri(
        reverse("events:ical_feed", args=[request.user.calendar_token])
    )

    context = {
        "event_rows": event_rows,
        "period": period,
        "type_slug": type_slug,
        "event_types": EventType.objects.all(),
        "can_manage_events": can_manage_events(request.user),
        "ical_url": ical_url,
    }
    if request.htmx:
        return render(request, "events/partials/event_list.html", context)
    return render(request, "events/list.html", context)


def event_detail_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Detailed view of a single Event and its attached Reglists."""
    event = get_object_or_404(
        Event.objects.select_related("event_type", "created_by").prefetch_related(
            "audience_groups", "reglists"
        ),
        pk=pk,
    )
    if not can_view_event(request.user, event):
        raise Http404("Händelsen hittades inte.")

    reglist_contexts = [
        _build_reglist_context(rl, request.user) for rl in event.reglists.order_by("pk")
    ]
    context = {
        "event": event,
        "reglist_contexts": reglist_contexts,
        "can_manage_events": can_manage_events(request.user),
    }
    return render(request, "events/detail.html", context)


@require_POST
def rsvp_view(request: HttpRequest, reglist_pk: int) -> HttpResponse:
    """Save or update the logged-in member's RSVP on a Reglist."""
    reglist = get_object_or_404(
        Reglist.objects.select_related("event", "admin_group"),
        pk=reglist_pk,
    )
    if reglist.event is not None and not can_view_event(request.user, reglist.event):
        raise Http404("Anmälningslistan hittades inte.")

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

    Registration.objects.update_or_create(
        reglist=reglist,
        member=request.user,
        defaults={
            "status": form.cleaned_data["status"],
            "comment": form.cleaned_data["comment"].strip(),
        },
    )

    if request.htmx:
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


def event_create_view(request: HttpRequest) -> HttpResponse:
    """Create a new calendar Event (and optional bundled Reglist)."""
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
