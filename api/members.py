from __future__ import annotations

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from django.db.models import Prefetch
from django.http import HttpRequest
from django.shortcuts import get_object_or_404
from django.utils import timezone
from ninja import File, Router, UploadedFile
from ninja.errors import HttpError

from api.schemas import (
    DirectoryMemberOut,
    DirectoryOut,
    DirectorySectionOut,
    DirectoryStatsOut,
    GroupOptionOut,
    MemberAdminUpsertIn,
    MemberPrivateOut,
    MemberProfileOut,
    MemberSelfUpdateIn,
    ProfileEventHistoryOut,
    ProfileRoleOut,
    ProfileTourOut,
)
from events.models import Event, EventSlot, RegistrationStatus
from events.services import can_manage_events, can_view_event
from gallery.services import MAX_PORTRAIT_BYTES, sanitize_uploaded_image
from groups.models import Group, GroupKind, GroupMembership
from groups.services import GroupResolver, get_request_resolver
from members.models import Member
from members.views import _directory_stats, _search_members, can_manage_members

router = Router(tags=["members"])


def _to_directory_member(m: Member) -> DirectoryMemberOut:
    return DirectoryMemberOut(
        id=m.pk,
        full_name=m.full_name,
        first_name=m.first_name,
        last_name=m.last_name,
        nickname=m.nickname,
        voice_part=m.voice_part,
        voice_part_display=m.get_voice_part_display() if m.voice_part else "",
        membership_status=m.membership_status,
        membership_status_display=m.get_membership_status_display(),
        email=m.email,
        phone_mobile=m.phone_mobile,
        photo_url=m.photo.url if m.photo else None,
        is_deceased=m.is_deceased,
    )


def _serialize_profile(
    member: Member,
    viewer: Member,
    resolver: GroupResolver | None = None,
) -> MemberProfileOut:
    active_resolver = resolver or GroupResolver()
    is_own = viewer.pk == member.pk
    can_view_strict_pii = is_own or viewer.is_staff
    can_view_admin_meta = can_view_strict_pii or can_manage_members(
        viewer, resolver=active_resolver
    )
    is_event_admin = can_manage_events(viewer, resolver=active_resolver)
    today = timezone.localdate()
    now = timezone.now()

    active_roles = [
        ProfileRoleOut(role_name=ra.role.name, start_date=ra.start_date, end_date=ra.end_date)
        for ra in member.role_assignments.active(today).select_related("role")
    ]
    historical_roles = [
        ProfileRoleOut(role_name=ra.role.name, start_date=ra.start_date, end_date=ra.end_date)
        for ra in member.role_assignments.historical(today)
        .select_related("role")
        .order_by("-end_date", "-start_date")
    ]

    tour_groups = list(
        Group.objects.filter(kind=GroupKind.TOUR, memberships__member=member)
        .prefetch_related(
            Prefetch(
                "tour_events",
                queryset=Event.objects.prefetch_related("audience_groups").order_by("-start_at"),
            )
        )
        .order_by("-year", "name")
    )
    tours = []
    for tg in tour_groups:
        ev_candidates = [
            ev
            for ev in tg.tour_events.all()
            if can_view_event(viewer, ev, active_resolver, is_event_admin=is_event_admin)
        ]
        linked_ev = ev_candidates[0] if ev_candidates else None
        tours.append(
            ProfileTourOut(
                group_id=tg.pk,
                group_name=tg.name,
                event_id=linked_ev.pk if linked_ev else None,
            )
        )

    other_groups = [
        GroupOptionOut(id=g.pk, name=g.name, slug=g.slug, kind=g.kind)
        for g in Group.objects.filter(
            kind__in=[GroupKind.MANUAL, GroupKind.CONTRACT_CHOIR],
            memberships__member=member,
        ).order_by("sort_order", "name")
    ]

    upcoming_regs = [
        ProfileEventHistoryOut(
            event_id=reg.reglist.event_id,
            title=reg.reglist.event.title if reg.reglist.event else reg.reglist.name,
            start_at=reg.reglist.event.start_at if reg.reglist.event else None,
            status_label=reg.get_status_display(),
        )
        for reg in member.registrations.filter(reglist__event__start_at__gte=now)
        .exclude(status=RegistrationStatus.PENDING)
        .select_related("reglist", "reglist__event")
        .prefetch_related("reglist__event__audience_groups")
        .order_by("reglist__event__start_at")[:20]
        if reg.reglist.event is None
        or can_view_event(viewer, reg.reglist.event, active_resolver, is_event_admin=is_event_admin)
    ][:10]
    upcoming_slots = [
        ProfileEventHistoryOut(
            event_id=slot.event_id,
            title=slot.event.title,
            start_at=slot.event.start_at,
            status_label=slot.get_voice_part_display(),
        )
        for slot in EventSlot.objects.filter(member=member, event__start_at__gte=now)
        .select_related("event")
        .prefetch_related("event__audience_groups")
        .order_by("event__start_at")[:20]
        if can_view_event(viewer, slot.event, active_resolver, is_event_admin=is_event_admin)
    ][:10]

    past_regs = [
        ProfileEventHistoryOut(
            event_id=reg.reglist.event_id,
            title=reg.reglist.event.title if reg.reglist.event else reg.reglist.name,
            start_at=reg.reglist.event.start_at if reg.reglist.event else None,
            status_label=reg.get_status_display(),
        )
        for reg in member.registrations.filter(reglist__event__start_at__lt=now)
        .exclude(status=RegistrationStatus.PENDING)
        .select_related("reglist", "reglist__event")
        .prefetch_related("reglist__event__audience_groups")
        .order_by("-reglist__event__start_at")[:20]
        if reg.reglist.event is None
        or can_view_event(viewer, reg.reglist.event, active_resolver, is_event_admin=is_event_admin)
    ][:10]
    past_slots = [
        ProfileEventHistoryOut(
            event_id=slot.event_id,
            title=slot.event.title,
            start_at=slot.event.start_at,
            status_label=slot.get_voice_part_display(),
        )
        for slot in EventSlot.objects.filter(member=member, event__start_at__lt=now)
        .select_related("event")
        .prefetch_related("event__audience_groups")
        .order_by("-event__start_at")[:20]
        if can_view_event(viewer, slot.event, active_resolver, is_event_admin=is_event_admin)
    ][:10]

    private_out = (
        MemberPrivateOut(
            personal_number=member.personal_number if can_view_strict_pii else "",
            musicum_card_type=member.musicum_card_type,
            musicum_card_type_display=member.get_musicum_card_type_display(),
            musicum_card_number=member.musicum_card_number,
            contact_method=member.contact_method,
            contact_method_display=member.get_contact_method_display(),
            receives_fracktuellt=member.receives_fracktuellt,
            calendar_token=member.calendar_token if can_view_strict_pii else "",
        )
        if can_view_admin_meta
        else None
    )

    group_ids = list(
        GroupMembership.objects.filter(
            member=member,
            group__kind__in=[GroupKind.MANUAL, GroupKind.TOUR, GroupKind.CONTRACT_CHOIR],
        ).values_list("group_id", flat=True)
    )

    return MemberProfileOut(
        id=member.pk,
        first_name=member.first_name,
        last_name=member.last_name,
        full_name=member.full_name,
        nickname=member.nickname,
        title=member.title,
        email=member.email,
        voice_part=member.voice_part,
        voice_part_display=member.get_voice_part_display() if member.voice_part else "",
        membership_status=member.membership_status,
        membership_status_display=member.get_membership_status_display(),
        deceased_date=member.deceased_date,
        is_deceased=member.is_deceased,
        is_active=member.is_active,
        photo_url=member.photo.url if member.photo else None,
        phone_mobile=member.phone_mobile,
        phone_home=member.phone_home,
        phone_work=member.phone_work,
        address_line1=member.address_line1,
        address_line2=member.address_line2,
        postal_address=member.postal_address,
        country=member.country,
        company=member.company,
        website=member.website,
        start_term=member.start_term,
        binder_number=str(member.binder_number) if member.binder_number is not None else "",
        member_date=member.member_date,
        wont_eat=member.wont_eat,
        notable_skills=member.notable_skills,
        bio=member.bio,
        swish_url=member.swish_url,
        is_own_profile=is_own,
        group_ids=group_ids,
        private=private_out,
        active_roles=active_roles,
        historical_roles=historical_roles,
        tours=tours,
        other_groups=other_groups,
        upcoming_events=[*upcoming_slots, *upcoming_regs],
        past_events=[*past_slots, *past_regs],
    )


@router.get("/", response=DirectoryOut)
def get_directory(request: HttpRequest, q: str = "") -> DirectoryOut:
    """Return Matrikel directory stats, sections, or search results."""
    resolver = get_request_resolver(request)
    stats_raw = _directory_stats(resolver=resolver)
    stats = DirectoryStatsOut(
        koren_count=int(stats_raw["koren_count"]),  # type: ignore[arg-type]
        aktiva_count=int(stats_raw["aktiva_count"]),  # type: ignore[arg-type]
        on_leave_count=int(stats_raw["on_leave_count"]),  # type: ignore[arg-type]
        voice_counts=stats_raw["voice_counts"],  # type: ignore[arg-type]
    )

    cleaned_q = q.strip()
    sections: list[DirectorySectionOut] = []
    search_results: list[DirectoryMemberOut] | None = None

    if cleaned_q:
        search_results = [_to_directory_member(m) for m in _search_members(cleaned_q)]
    else:
        all_members = {m.pk: m for m in Member.objects.all().order_by("last_name", "first_name")}
        for group in Group.objects.filter(show_in_matrikel=True).order_by("sort_order", "name"):
            mids = resolver.member_ids(group.pk)
            group_members = sorted(
                (all_members[mid] for mid in mids if mid in all_members),
                key=lambda m: (m.last_name, m.first_name),
            )
            sections.append(
                DirectorySectionOut(
                    title=group.name,
                    email_address=group.email_address,
                    count=len(group_members),
                    default_open=group.slug.startswith("stamma-") or group.slug == "styrelse",
                    members=[_to_directory_member(m) for m in group_members],
                )
            )
        deceased = [m for m in all_members.values() if m.deceased_date is not None]
        if deceased:
            sections.append(
                DirectorySectionOut(
                    title="Avlidna",
                    email_address="",
                    count=len(deceased),
                    default_open=False,
                    members=[_to_directory_member(m) for m in deceased],
                )
            )

    manageable = [
        GroupOptionOut(id=g.pk, name=g.name, slug=g.slug, kind=g.kind)
        for g in Group.objects.filter(
            kind__in=[GroupKind.MANUAL, GroupKind.TOUR, GroupKind.CONTRACT_CHOIR]
        ).order_by("sort_order", "name")
    ]
    return DirectoryOut(
        stats=stats,
        sections=sections,
        search_results=search_results,
        manageable_groups=manageable,
    )


@router.patch("/me", response=MemberProfileOut)
def update_my_profile(request: HttpRequest, payload: MemberSelfUpdateIn) -> MemberProfileOut:
    """Self-service profile update (strictly excludes privileged status/voice/group fields)."""
    user: Member = request.user  # type: ignore[assignment]
    for field in (
        "first_name",
        "last_name",
        "nickname",
        "title",
        "phone_mobile",
        "phone_home",
        "phone_work",
        "address_line1",
        "address_line2",
        "postal_address",
        "country",
        "company",
        "website",
        "wont_eat",
        "notable_skills",
        "bio",
        "contact_method",
        "receives_fracktuellt",
        "personal_number",
    ):
        setattr(user, field, getattr(payload, field))
    try:
        user.full_clean(exclude=["password"])
    except DjangoValidationError as exc:
        raise HttpError(400, "; ".join(exc.messages)) from exc
    user.save()
    return _serialize_profile(user, user, resolver=get_request_resolver(request))


@router.post("/me/photo", response=MemberProfileOut)
def upload_my_photo(
    request: HttpRequest,
    file: UploadedFile = File(...),  # noqa: B008
) -> MemberProfileOut:
    user: Member = request.user  # type: ignore[assignment]
    try:
        clean_photo = sanitize_uploaded_image(file, MAX_PORTRAIT_BYTES, max_dimension=1200)
    except ValueError as exc:
        raise HttpError(400, str(exc)) from exc
    user.photo = clean_photo  # type: ignore[assignment]
    user.save(update_fields=["photo"])
    return _serialize_profile(user, user, resolver=get_request_resolver(request))


@router.get("/{member_id}", response=MemberProfileOut)
def get_member_profile(request: HttpRequest, member_id: int) -> MemberProfileOut:
    member = get_object_or_404(Member, pk=member_id)
    return _serialize_profile(
        member,
        request.user,
        resolver=get_request_resolver(request),  # type: ignore[arg-type]
    )


def _apply_member_admin_upsert(
    member: Member, payload: MemberAdminUpsertIn, is_new: bool
) -> Member:
    cleaned_email = payload.email.strip().lower() if payload.email else None
    member.first_name = payload.first_name.strip()
    member.last_name = payload.last_name.strip()
    member.nickname = payload.nickname.strip()
    member.email = cleaned_email or None
    member.voice_part = payload.voice_part
    member.membership_status = payload.membership_status
    member.start_term = payload.start_term.strip()
    raw_binder = payload.binder_number.strip()
    if raw_binder:
        try:
            member.binder_number = int(raw_binder)
        except ValueError as exc:
            raise HttpError(400, "Pärmnummer måste vara ett heltal.") from exc
    else:
        member.binder_number = None
    member.member_date = payload.member_date
    member.deceased_date = payload.deceased_date
    member.musicum_card_type = payload.musicum_card_type
    member.musicum_card_number = payload.musicum_card_number.strip()
    member.receives_fracktuellt = payload.receives_fracktuellt
    member.is_active = payload.is_active
    if is_new and not member.password:
        member.set_unusable_password()
    try:
        member.full_clean(exclude=["password"])
        member.save()
    except DjangoValidationError as exc:
        raise HttpError(400, "; ".join(exc.messages)) from exc
    except IntegrityError as exc:
        raise HttpError(400, "En medlem med den e-postadressen finns redan.") from exc

    selected_groups = list(
        Group.objects.filter(
            pk__in=payload.member_group_ids,
            kind__in=[GroupKind.MANUAL, GroupKind.TOUR, GroupKind.CONTRACT_CHOIR],
        )
    )
    selected_ids = {g.pk for g in selected_groups}
    GroupMembership.objects.filter(
        member=member,
        group__kind__in=[GroupKind.MANUAL, GroupKind.TOUR, GroupKind.CONTRACT_CHOIR],
    ).exclude(group_id__in=selected_ids).delete()
    for g in selected_groups:
        GroupMembership.objects.get_or_create(group=g, member=member)
    return member


@router.post("/", response=MemberProfileOut)
def create_member(request: HttpRequest, payload: MemberAdminUpsertIn) -> MemberProfileOut:
    user: Member = request.user  # type: ignore[assignment]
    if not can_manage_members(user):
        raise HttpError(403, "Du har inte behörighet att lägga till medlemmar.")
    created = _apply_member_admin_upsert(Member(), payload, is_new=True)
    return _serialize_profile(created, user)


@router.patch("/{member_id}", response=MemberProfileOut)
def admin_update_member(
    request: HttpRequest,
    member_id: int,
    payload: MemberAdminUpsertIn,
) -> MemberProfileOut:
    user: Member = request.user  # type: ignore[assignment]
    resolver = get_request_resolver(request)
    if not can_manage_members(user, resolver=resolver):
        raise HttpError(403, "Du har inte behörighet att redigera medlemmar.")
    member = get_object_or_404(Member, pk=member_id)
    if (member.is_superuser or member.is_staff) and not user.is_superuser:
        raise HttpError(403, "Endast superadministratörer kan redigera systemadministratörer.")
    updated = _apply_member_admin_upsert(member, payload, is_new=False)
    return _serialize_profile(updated, user, resolver=resolver)


@router.post("/{member_id}/photo", response=MemberProfileOut)
def admin_upload_member_photo(
    request: HttpRequest,
    member_id: int,
    file: UploadedFile = File(...),  # noqa: B008
) -> MemberProfileOut:
    user: Member = request.user  # type: ignore[assignment]
    resolver = get_request_resolver(request)
    if not can_manage_members(user, resolver=resolver):
        raise HttpError(403, "Du har inte behörighet att ändra medlemmars porträtt.")
    member = get_object_or_404(Member, pk=member_id)
    if (member.is_superuser or member.is_staff) and not user.is_superuser:
        raise HttpError(403, "Endast superadministratörer kan redigera systemadministratörer.")
    try:
        clean_photo = sanitize_uploaded_image(file, MAX_PORTRAIT_BYTES, max_dimension=1200)
    except ValueError as exc:
        raise HttpError(400, str(exc)) from exc
    member.photo = clean_photo  # type: ignore[assignment]
    member.save(update_fields=["photo"])
    return _serialize_profile(member, user, resolver=resolver)
