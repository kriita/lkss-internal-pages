from __future__ import annotations

from django.contrib import messages
from django.db.models import Case, IntegerField, Q, QuerySet, Value, When
from django.http import HttpRequest, HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from config.csv_utils import csv_download_response
from events.models import EventSlot, RegistrationStatus
from groups.models import Group, GroupKind
from groups.services import (
    GroupResolver,
    member_in_group,
    resolve_group_members,
)
from members.forms import MemberAdminForm, MemberSelfEditForm
from members.models import Member, MembershipStatus, VoicePart


def can_manage_members(member: Member, resolver: GroupResolver | None = None) -> bool:
    """Return True if member can create/edit members and export directory CSVs."""
    if member.is_superuser or member.is_staff:
        return True
    if resolver is not None:
        return resolver.member_in_slug(member.pk, "matrikeladministratorer")
    return member_in_group(member, "matrikeladministratorer")


def _search_members(query: str) -> QuerySet[Member]:
    """Filter members by whitespace-separated tokens across name, email, skills, and part."""
    qs = Member.objects.all()
    for token in query.split():
        qs = qs.filter(
            Q(first_name__icontains=token)
            | Q(last_name__icontains=token)
            | Q(nickname__icontains=token)
            | Q(email__icontains=token)
            | Q(voice_part__icontains=token)
            | Q(notable_skills__icontains=token)
            | Q(start_term__icontains=token)
            | Q(legacy_username__icontains=token)
        )
    return qs.annotate(
        is_deceased_order=Case(
            When(deceased_date__isnull=False, then=Value(1)),
            default=Value(0),
            output_field=IntegerField(),
        )
    ).order_by("is_deceased_order", "last_name", "first_name")


def _directory_stats(resolver: GroupResolver | None = None) -> dict[str, object]:
    """Compute choir and active counts for the Matrikel header."""
    active_resolver = resolver or GroupResolver()
    koren_ids = active_resolver.member_ids_by_slug("koren")
    if koren_ids:
        koren_parts = [
            str(active_resolver.living_members[mid]["voice_part"])
            for mid in koren_ids
            if mid in active_resolver.living_members
        ]
    else:
        koren_parts = [
            str(m["voice_part"])
            for m in active_resolver.living_members.values()
            if m["membership_status"] == MembershipStatus.ACTIVE
        ]

    voice_counts = {
        VoicePart.T1: 0,
        VoicePart.T2: 0,
        VoicePart.B1: 0,
        VoicePart.B2: 0,
        VoicePart.DIR: 0,
    }
    koren_total = 0
    for part in koren_parts:
        koren_total += 1
        if part in voice_counts:
            voice_counts[part] += 1

    on_leave_count = sum(
        1
        for m in active_resolver.living_members.values()
        if m["membership_status"] == MembershipStatus.ON_LEAVE
    )

    aktiva_ids = active_resolver.member_ids_by_slug("aktiva")
    aktiva_count = (
        len(aktiva_ids)
        if aktiva_ids
        else sum(
            1
            for m in active_resolver.living_members.values()
            if m["membership_status"] in (MembershipStatus.ACTIVE, MembershipStatus.ON_LEAVE)
        )
    )

    return {
        "koren_count": koren_total,
        "voice_counts": voice_counts,
        "on_leave_count": on_leave_count,
        "aktiva_count": aktiva_count,
    }


def _build_directory_context(query: str, user: Member) -> dict[str, object]:
    context: dict[str, object] = {
        "query": query,
        "can_manage_members": can_manage_members(user),
        **_directory_stats(),
    }
    if query:
        results = list(_search_members(query))
        context["search_results"] = results
        context["sections"] = []
    else:
        sections: list[dict[str, object]] = []
        matrikel_groups = Group.objects.filter(show_in_matrikel=True).order_by("sort_order", "name")
        for group in matrikel_groups:
            group_members = list(resolve_group_members(group))
            sections.append(
                {
                    "title": group.name,
                    "email_address": group.email_address,
                    "members": group_members,
                    "count": len(group_members),
                    "default_open": group.slug.startswith("stamma-") or group.slug == "styrelse",
                }
            )

        deceased_members = list(
            Member.objects.filter(deceased_date__isnull=False).order_by("last_name", "first_name")
        )
        if deceased_members:
            sections.append(
                {
                    "title": "Avlidna",
                    "email_address": "",
                    "members": deceased_members,
                    "count": len(deceased_members),
                    "default_open": False,
                }
            )

        context["search_results"] = None
        context["sections"] = sections
    return context


def directory_view(request: HttpRequest) -> HttpResponse:
    """Searchable Matrikel directory with collapsible voice/role sections."""
    query = request.GET.get("q", "").strip()
    context = _build_directory_context(query, request.user)
    if request.htmx:
        return render(request, "members/partials/directory_results.html", context)
    return render(request, "members/directory.html", context)


def profile_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Kjamiz-inspired rich member profile page."""
    member = get_object_or_404(Member, pk=pk)
    is_own_profile = request.user.pk == member.pk
    can_view_private = is_own_profile or request.user.is_staff
    today = timezone.localdate()
    now = timezone.now()

    active_roles = list(member.role_assignments.active(today).select_related("role"))
    historical_roles = list(
        member.role_assignments.historical(today)
        .select_related("role")
        .order_by("-end_date", "-start_date")
    )
    tour_groups = list(
        Group.objects.filter(kind=GroupKind.TOUR, memberships__member=member)
        .prefetch_related("tour_events")
        .order_by("-year", "name")
    )
    tours = [
        {
            "group": tour,
            "event": tour.tour_events.order_by("-start_at").first(),
        }
        for tour in tour_groups
    ]
    other_groups = list(
        Group.objects.filter(
            kind__in=[GroupKind.MANUAL, GroupKind.CONTRACT_CHOIR],
            memberships__member=member,
        ).order_by("sort_order", "name")
    )

    upcoming_registrations = list(
        member.registrations.filter(reglist__event__start_at__gte=now)
        .exclude(status=RegistrationStatus.PENDING)
        .select_related("reglist", "reglist__event", "reglist__event__event_type")
        .order_by("reglist__event__start_at")[:10]
    )
    past_registrations = list(
        member.registrations.filter(reglist__event__start_at__lt=now)
        .exclude(status=RegistrationStatus.PENDING)
        .select_related("reglist", "reglist__event", "reglist__event__event_type")
        .order_by("-reglist__event__start_at")[:10]
    )
    upcoming_slots = list(
        EventSlot.objects.filter(member=member, event__start_at__gte=now)
        .select_related("event", "event__event_type")
        .order_by("event__start_at")[:10]
    )
    past_slots = list(
        EventSlot.objects.filter(member=member, event__start_at__lt=now)
        .select_related("event", "event__event_type")
        .order_by("-event__start_at")[:10]
    )

    context = {
        "member": member,
        "is_own_profile": is_own_profile,
        "can_view_private": can_view_private,
        "can_manage_members": can_manage_members(request.user),
        "active_roles": active_roles,
        "historical_roles": historical_roles,
        "tours": tours,
        "other_groups": other_groups,
        "upcoming_registrations": upcoming_registrations,
        "past_registrations": past_registrations,
        "upcoming_slots": upcoming_slots,
        "past_slots": past_slots,
    }
    return render(request, "members/profile.html", context)


def my_profile_view(request: HttpRequest) -> HttpResponse:
    """Redirect logged-in member to their own profile page."""
    return redirect("members:profile", pk=request.user.pk)


def edit_profile_view(request: HttpRequest) -> HttpResponse:
    """Self-service profile edit view for the currently logged-in member."""
    form = MemberSelfEditForm(
        request.POST or None,
        request.FILES or None,
        instance=request.user,
    )
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Din profil har uppdaterats.")
        return redirect("members:profile", pk=request.user.pk)
    return render(request, "members/edit_profile.html", {"form": form})


def member_create_view(request: HttpRequest) -> HttpResponse:
    """Create a new Member directly from Matrikel (Matrikeladministratörer / staff)."""
    if not can_manage_members(request.user):
        return HttpResponseForbidden("Du har inte behörighet att lägga till medlemmar.")

    form = MemberAdminForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        created = form.save()
        messages.success(request, f"{created.full_name} har lagts till i matrikeln.")
        return redirect("members:profile", pk=created.pk)

    return render(
        request,
        "members/member_admin_form.html",
        {"form": form, "is_edit": False},
    )


def member_admin_edit_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Inline admin edit of a member's status, voice part, Musicum card, and groups."""
    if not can_manage_members(request.user):
        return HttpResponseForbidden("Du har inte behörighet att redigera medlemmar.")

    member = get_object_or_404(Member, pk=pk)
    form = MemberAdminForm(request.POST or None, instance=member)
    if request.method == "POST" and form.is_valid():
        updated = form.save()
        messages.success(request, f"Uppgifterna för {updated.full_name} har sparats.")
        return redirect("members:profile", pk=updated.pk)

    return render(
        request,
        "members/member_admin_form.html",
        {"form": form, "member": member, "is_edit": True},
    )


def export_members_csv_view(request: HttpRequest) -> HttpResponse:
    """Export all members as UTF-8 BOM CSV (Matrikeladministratörer / staff)."""
    if not can_manage_members(request.user):
        return HttpResponseForbidden("Du har inte behörighet att exportera matrikeln.")

    headers = [
        "Förnamn",
        "Efternamn",
        "Smeknamn",
        "E-post",
        "Stämma",
        "Körstatus",
        "Starttermin",
        "Pärmnummer",
        "Mobil",
        "Adress",
        "Postadress",
        "Allergier",
        "Musicum-kort",
        "Kortnummer",
        "Mottar Fracktuellt",
        "Avliden",
    ]
    rows = [
        [
            m.first_name,
            m.last_name,
            m.nickname,
            m.email or "",
            m.get_voice_part_display() if m.voice_part else "",
            m.get_membership_status_display(),
            m.start_term,
            m.binder_number,
            m.phone_mobile,
            m.address_line1,
            m.postal_address,
            m.wont_eat,
            m.get_musicum_card_type_display(),
            m.musicum_card_number,
            "Ja" if m.receives_fracktuellt else "Nej",
            m.deceased_date.isoformat() if m.deceased_date else "",
        ]
        for m in Member.objects.all().order_by("last_name", "first_name")
    ]
    return csv_download_response("lkss-medlemmar.csv", headers, rows)


def export_google_groups_csv_view(request: HttpRequest) -> HttpResponse:
    """Export Google Groups bulk-import CSV for all groups with an email address."""
    resolver = GroupResolver()
    if not can_manage_members(request.user, resolver=resolver):  # type: ignore[arg-type]
        return HttpResponseForbidden("Du har inte behörighet att exportera Google Groups.")

    headers = ["Group Email [Required]", "Member Email", "Member Role"]
    rows = []
    for group in Group.objects.exclude(email_address="").order_by("sort_order", "name"):
        for email in resolver.mailing_list_recipients(group.email_address):
            rows.append([group.email_address.lower(), email, "MEMBER"])
    return csv_download_response("lkss-google-groups-import.csv", headers, rows)
