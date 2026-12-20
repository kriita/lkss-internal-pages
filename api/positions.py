from __future__ import annotations

from datetime import timedelta

from django.http import HttpRequest
from django.shortcuts import get_object_or_404
from django.utils import timezone
from ninja import Router
from ninja.errors import HttpError

from api.schemas import (
    MessageOut,
    PositionOrganOut,
    PositionRoleOut,
    PositionsOverviewOut,
    RoleAssignIn,
    RoleAssignmentOut,
)
from api.serializers import serialize_member_brief
from groups.models import Role, RoleAssignment
from groups.services import build_positions_overview, can_manage_positions, get_request_resolver
from members.models import Member

router = Router(tags=["positions"])


def _serialize_role_item(item: dict[str, object]) -> PositionRoleOut:
    role: Role = item["role"]  # type: ignore[assignment]
    assignments: list[RoleAssignment] = item["assignments"]  # type: ignore[assignment]
    return PositionRoleOut(
        id=role.pk,
        name=role.name,
        short_code=role.short_code,
        email_address=role.email_address,
        description=role.description,
        vu_contact=role.vu_contact,
        expected_seats=int(item["expected_seats"]),  # type: ignore[arg-type]
        assignments=[
            RoleAssignmentOut(
                id=ra.pk,
                member=serialize_member_brief(ra.member),  # type: ignore[arg-type]
                start_date=ra.start_date,
            )
            for ra in assignments
        ],
        active_count=int(item["active_count"]),  # type: ignore[arg-type]
        vacant_seats=int(item["vacant_seats"]),  # type: ignore[arg-type]
        is_vacant=bool(item["is_vacant"]),
        is_partially_vacant=bool(item["is_partially_vacant"]),
    )


@router.get("/", response=PositionsOverviewOut)
def get_positions(request: HttpRequest, only_vacant: bool = False) -> PositionsOverviewOut:
    """Return Arbetsordning 2027 choir organs, roles, holders, and vacancy counts."""
    overview = build_positions_overview(only_vacant=only_vacant)
    sections_out = [
        PositionOrganOut(
            organ=str(sec["organ"]),
            title=str(sec["title"]),
            short_code=str(sec["short_code"]),
            email_address=str(sec["email_address"]),
            vu_contact=str(sec["vu_contact"]),
            associated_label=str(sec["associated_label"]),
            core_roles=[_serialize_role_item(item) for item in sec["core_roles"]],  # type: ignore[attr-defined]
            associated_roles=[
                _serialize_role_item(item)
                for item in sec["associated_roles"]  # type: ignore[attr-defined]
            ],
        )
        for sec in overview["sections"]  # type: ignore[attr-defined]
    ]
    user: Member = request.user  # type: ignore[assignment]
    candidates: list[Member] = (
        list(Member.objects.filter(deceased_date__isnull=True).order_by("last_name", "first_name"))
        if can_manage_positions(user, resolver=get_request_resolver(request))
        else []
    )
    return PositionsOverviewOut(
        sections=sections_out,
        standing_role_count=int(overview["standing_role_count"]),  # type: ignore[arg-type]
        filled_role_count=int(overview["filled_role_count"]),  # type: ignore[arg-type]
        vacant_role_count=int(overview["vacant_role_count"]),  # type: ignore[arg-type]
        active_members=[serialize_member_brief(m) for m in candidates if m is not None],  # type: ignore[misc]
    )


@router.post("/{role_id}/assign", response=MessageOut)
def assign_role(request: HttpRequest, role_id: int, payload: RoleAssignIn) -> MessageOut:
    """Assign a living member to a Role starting today."""
    user: Member = request.user  # type: ignore[assignment]
    if not can_manage_positions(user):
        raise HttpError(403, "Du har inte behörighet att tillsätta poster.")
    role = get_object_or_404(Role, pk=role_id)
    member = get_object_or_404(Member, pk=payload.member_id, deceased_date__isnull=True)
    today = timezone.localdate()
    already_active = RoleAssignment.objects.active(today).filter(role=role, member=member).exists()
    if not already_active:
        RoleAssignment.objects.create(role=role, member=member, start_date=today)
    return MessageOut(detail=f"{member.full_name} har tillsatts som {role.name}.")


@router.post("/assignments/{assignment_id}/end", response=MessageOut)
def end_assignment(request: HttpRequest, assignment_id: int) -> MessageOut:
    """End an active RoleAssignment immediately."""
    user: Member = request.user  # type: ignore[assignment]
    if not can_manage_positions(user):
        raise HttpError(403, "Du har inte behörighet att avsluta mandat.")
    assignment = get_object_or_404(RoleAssignment.objects.select_related("role"), pk=assignment_id)
    today = timezone.localdate()
    if assignment.start_date is not None and assignment.start_date >= today:
        assignment.delete()
    else:
        assignment.end_date = today - timedelta(days=1)
        assignment.save(update_fields=["end_date"])
    return MessageOut(detail="Mandatet har avslutats.")
