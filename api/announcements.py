from __future__ import annotations

from django.http import HttpRequest
from django.shortcuts import get_object_or_404
from ninja import Router
from ninja.errors import HttpError

from api.schemas import AnnouncementIn, AnnouncementOut, MessageOut
from api.serializers import serialize_announcement
from events.models import Announcement
from events.services import can_manage_announcements
from members.models import Member

router = Router(tags=["announcements"])


@router.get("/", response=list[AnnouncementOut])
def list_announcements(request: HttpRequest) -> list[AnnouncementOut]:
    return [serialize_announcement(post) for post in Announcement.objects.select_related("author")]


@router.post("/", response=AnnouncementOut)
def create_announcement(request: HttpRequest, payload: AnnouncementIn) -> AnnouncementOut:
    user: Member = request.user  # type: ignore[assignment]
    if not can_manage_announcements(user):
        raise HttpError(403, "Du har inte behörighet att skapa anslag.")
    if not payload.title.strip() or not payload.body.strip():
        raise HttpError(400, "Rubrik och innehåll måste fyllas i.")
    post = Announcement.objects.create(
        title=payload.title.strip(),
        body=payload.body.strip(),
        is_pinned=payload.is_pinned,
        author=user,
    )
    return serialize_announcement(post)


@router.patch("/{announcement_id}", response=AnnouncementOut)
def update_announcement(
    request: HttpRequest,
    announcement_id: int,
    payload: AnnouncementIn,
) -> AnnouncementOut:
    user: Member = request.user  # type: ignore[assignment]
    if not can_manage_announcements(user):
        raise HttpError(403, "Du har inte behörighet att redigera anslag.")
    post = get_object_or_404(Announcement, pk=announcement_id)
    if not payload.title.strip() or not payload.body.strip():
        raise HttpError(400, "Rubrik och innehåll måste fyllas i.")
    post.title = payload.title.strip()
    post.body = payload.body.strip()
    post.is_pinned = payload.is_pinned
    post.save(update_fields=["title", "body", "is_pinned", "updated_at"])
    return serialize_announcement(post)


@router.delete("/{announcement_id}", response=MessageOut)
def delete_announcement(request: HttpRequest, announcement_id: int) -> MessageOut:
    user: Member = request.user  # type: ignore[assignment]
    if not can_manage_announcements(user):
        raise HttpError(403, "Du har inte behörighet att ta bort anslag.")
    post = get_object_or_404(Announcement, pk=announcement_id)
    post.delete()
    return MessageOut(detail="Anslaget har tagits bort.")
