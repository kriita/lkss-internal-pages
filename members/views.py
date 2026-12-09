from __future__ import annotations

from django.contrib import messages
from django.db.models import Case, IntegerField, Q, QuerySet, Value, When
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from groups.models import Group, GroupKind
from groups.services import resolve_group_members
from members.forms import MemberSelfEditForm
from members.models import Member, MembershipStatus, VoicePart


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


def _directory_stats() -> dict[str, object]:
    """Compute choir and active counts for the Matrikel header."""
    koren_group = Group.objects.filter(slug="koren").first()
    if koren_group is not None:
        koren_qs = resolve_group_members(koren_group)
    else:
        koren_qs = Member.objects.filter(
            deceased_date__isnull=True,
            membership_status=MembershipStatus.ACTIVE,
        )

    voice_counts = {
        VoicePart.T1: 0,
        VoicePart.T2: 0,
        VoicePart.B1: 0,
        VoicePart.B2: 0,
        VoicePart.DIR: 0,
    }
    koren_total = 0
    for part in koren_qs.values_list("voice_part", flat=True):
        koren_total += 1
        if part in voice_counts:
            voice_counts[part] += 1

    on_leave_count = Member.objects.filter(
        deceased_date__isnull=True,
        membership_status=MembershipStatus.ON_LEAVE,
    ).count()

    aktiva_group = Group.objects.filter(slug="aktiva").first()
    if aktiva_group is not None:
        aktiva_count = resolve_group_members(aktiva_group).count()
    else:
        aktiva_count = Member.objects.filter(
            deceased_date__isnull=True,
            membership_status__in=[MembershipStatus.ACTIVE, MembershipStatus.ON_LEAVE],
        ).count()

    return {
        "koren_count": koren_total,
        "voice_counts": voice_counts,
        "on_leave_count": on_leave_count,
        "aktiva_count": aktiva_count,
    }


def _build_directory_context(query: str) -> dict[str, object]:
    context: dict[str, object] = {
        "query": query,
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
    context = _build_directory_context(query)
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
    tours = list(
        Group.objects.filter(kind=GroupKind.TOUR, memberships__member=member).order_by(
            "-year", "name"
        )
    )
    other_groups = list(
        Group.objects.filter(
            kind__in=[GroupKind.MANUAL, GroupKind.CONTRACT_CHOIR],
            memberships__member=member,
        ).order_by("sort_order", "name")
    )

    upcoming_registrations = list(
        member.registrations.filter(reglist__event__start_at__gte=now)
        .select_related("reglist", "reglist__event", "reglist__event__event_type")
        .order_by("reglist__event__start_at")[:10]
    )
    past_registrations = list(
        member.registrations.filter(reglist__event__start_at__lt=now)
        .select_related("reglist", "reglist__event", "reglist__event__event_type")
        .order_by("-reglist__event__start_at")[:10]
    )

    context = {
        "member": member,
        "is_own_profile": is_own_profile,
        "can_view_private": can_view_private,
        "active_roles": active_roles,
        "historical_roles": historical_roles,
        "tours": tours,
        "other_groups": other_groups,
        "upcoming_registrations": upcoming_registrations,
        "past_registrations": past_registrations,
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
