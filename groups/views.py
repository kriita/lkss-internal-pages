from __future__ import annotations

from datetime import timedelta

from django.contrib import messages
from django.http import HttpRequest, HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from groups.models import Role, RoleAssignment
from groups.services import (
    build_positions_overview,
    build_single_role_item,
    can_manage_positions,
)
from members.models import Member


def positions_view(request: HttpRequest) -> HttpResponse:
    """Display choir organs, roles, current holders, and vacant positions."""
    filter_mode = request.GET.get("filter", "alla").strip()
    if filter_mode not in {"alla", "vakanta"}:
        filter_mode = "alla"

    overview = build_positions_overview(only_vacant=(filter_mode == "vakanta"))
    context = {
        **overview,
        "filter_mode": filter_mode,
        "can_manage_positions": can_manage_positions(request.user),
    }
    if request.htmx:
        return render(request, "groups/partials/positions_list.html", context)
    return render(request, "groups/positions.html", context)


def role_edit_view(request: HttpRequest, role_pk: int) -> HttpResponse:
    """Render inline HTMX edit form (or cancel back to read row) for a Role."""
    if not can_manage_positions(request.user):
        return HttpResponseForbidden("Du har inte behörighet att ändra poster.")

    role = get_object_or_404(Role, pk=role_pk)
    item = build_single_role_item(role)
    if request.GET.get("cancel") == "1":
        return render(
            request,
            "groups/partials/role_row.html",
            {"item": item, "can_manage_positions": True},
        )

    candidates = Member.objects.filter(deceased_date__isnull=True).order_by(
        "last_name", "first_name"
    )
    return render(
        request,
        "groups/partials/role_edit_row.html",
        {
            "item": item,
            "candidates": candidates,
            "today": timezone.localdate().isoformat(),
        },
    )


@require_POST
def role_assign_view(request: HttpRequest, role_pk: int) -> HttpResponse:
    """Assign a member to a Role starting today (or selected date)."""
    if not can_manage_positions(request.user):
        return HttpResponseForbidden("Du har inte behörighet att tillsätta poster.")

    role = get_object_or_404(Role, pk=role_pk)
    member_id = request.POST.get("member_id", "").strip()
    if not member_id:
        return HttpResponseForbidden("Välj en medlem.")

    member = get_object_or_404(Member, pk=member_id, deceased_date__isnull=True)
    today = timezone.localdate()

    # Avoid duplicate open assignment for same member + role
    already_active = RoleAssignment.objects.active(today).filter(role=role, member=member).exists()
    if not already_active:
        RoleAssignment.objects.create(
            role=role,
            member=member,
            start_date=today,
        )

    if request.htmx:
        item = build_single_role_item(role)
        return render(
            request,
            "groups/partials/role_row.html",
            {"item": item, "can_manage_positions": True},
        )
    messages.success(request, f"{member.full_name} har tillsatts som {role.name}.")
    return redirect("groups:positions")


@require_POST
def assignment_end_view(request: HttpRequest, assignment_pk: int) -> HttpResponse:
    """End an active RoleAssignment by setting end_date to today."""
    if not can_manage_positions(request.user):
        return HttpResponseForbidden("Du har inte behörighet att avsluta mandat.")

    assignment = get_object_or_404(RoleAssignment.objects.select_related("role"), pk=assignment_pk)
    role = assignment.role
    today = timezone.localdate()
    if assignment.start_date is not None and assignment.start_date >= today:
        assignment.delete()
    else:
        assignment.end_date = today - timedelta(days=1)
        assignment.save(update_fields=["end_date"])

    if request.htmx:
        item = build_single_role_item(role)
        return render(
            request,
            "groups/partials/role_row.html",
            {"item": item, "can_manage_positions": True},
        )
    messages.success(request, f"Mandatet för {role.name} har avslutats.")
    return redirect("groups:positions")
