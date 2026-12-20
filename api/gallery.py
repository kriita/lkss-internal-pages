from __future__ import annotations

from django.db.models import Count
from django.http import HttpRequest
from django.shortcuts import get_object_or_404
from ninja import File, Form, Router, UploadedFile
from ninja.errors import HttpError

from api.schemas import (
    MessageOut,
    PhotoAlbumDetailOut,
    PhotoAlbumIn,
    PhotoAlbumListOut,
    PhotoOut,
)
from api.serializers import serialize_member_brief
from events.models import Event
from events.services import can_manage_events, can_view_event
from gallery.models import Photo, PhotoAlbum
from gallery.services import (
    MAX_GALLERY_PHOTO_BYTES,
    can_manage_gallery,
    sanitize_uploaded_image,
)
from groups.models import Group
from groups.services import get_request_resolver
from members.models import Member, MembershipStatus

router = Router(tags=["gallery"])


def _serialize_photo(photo: Photo, user: Member) -> PhotoOut:
    can_del = can_manage_gallery(user) or (photo.uploaded_by_id == user.pk)
    return PhotoOut(
        id=photo.pk,
        album_id=photo.album_id,
        image_url=photo.image.url,
        caption=photo.caption,
        taken_at=photo.taken_at,
        uploaded_by=serialize_member_brief(photo.uploaded_by),
        created_at=photo.created_at,
        can_delete=can_del,
    )


def _serialize_album_detail(album: PhotoAlbum, user: Member) -> PhotoAlbumDetailOut:
    photos = list(album.photos.select_related("uploaded_by").order_by("created_at", "pk"))
    return PhotoAlbumDetailOut(
        id=album.pk,
        title=album.title,
        description=album.description,
        cover_photo_id=album.cover_photo_id,
        event_id=album.event_id,
        event_title=album.event.title if album.event else None,
        tour_group_id=album.tour_group_id,
        tour_group_name=album.tour_group.name if album.tour_group else None,
        created_by=serialize_member_brief(album.created_by),
        created_at=album.created_at,
        photos=[_serialize_photo(p, user) for p in photos],
    )


@router.get("/albums", response=list[PhotoAlbumListOut])
def list_albums(request: HttpRequest) -> list[PhotoAlbumListOut]:
    user: Member = request.user  # type: ignore[assignment]
    resolver = get_request_resolver(request)
    is_event_admin = can_manage_events(user, resolver=resolver)
    albums = (
        PhotoAlbum.objects.select_related("cover_photo", "event", "tour_group")
        .prefetch_related("event__audience_groups")
        .annotate(photo_count=Count("photos"))
        .order_by("-created_at")
    )
    visible_albums = [
        a
        for a in albums
        if a.event is None or can_view_event(user, a.event, resolver, is_event_admin=is_event_admin)
    ]
    return [
        PhotoAlbumListOut(
            id=a.pk,
            title=a.title,
            description=a.description,
            cover_url=a.cover_photo.image.url if a.cover_photo else None,
            photo_count=a.photo_count,  # type: ignore[attr-defined]
            event_id=a.event_id,
            event_title=a.event.title if a.event else None,
            tour_group_name=a.tour_group.name if a.tour_group else None,
            created_at=a.created_at,
        )
        for a in visible_albums
    ]


@router.post("/albums", response=PhotoAlbumDetailOut)
def create_album(request: HttpRequest, payload: PhotoAlbumIn) -> PhotoAlbumDetailOut:
    user: Member = request.user  # type: ignore[assignment]
    if not can_manage_gallery(user):
        raise HttpError(403, "Du har inte behörighet att skapa fotoalbum.")
    if not payload.title.strip():
        raise HttpError(400, "Titel krävs.")

    event = get_object_or_404(Event, pk=payload.event_id) if payload.event_id else None
    tour = get_object_or_404(Group, pk=payload.tour_group_id) if payload.tour_group_id else None
    album = PhotoAlbum.objects.create(
        title=payload.title.strip(),
        description=payload.description.strip(),
        event=event,
        tour_group=tour,
        created_by=user,
    )
    return _serialize_album_detail(album, user)


@router.get("/albums/{album_id}", response=PhotoAlbumDetailOut)
def get_album(request: HttpRequest, album_id: int) -> PhotoAlbumDetailOut:
    user: Member = request.user  # type: ignore[assignment]
    album = get_object_or_404(
        PhotoAlbum.objects.select_related("event", "tour_group", "created_by").prefetch_related(
            "event__audience_groups"
        ),
        pk=album_id,
    )
    if album.event is not None and not can_view_event(
        user, album.event, get_request_resolver(request)
    ):
        raise HttpError(404, "Albumet hittades inte.")
    return _serialize_album_detail(album, user)


@router.patch("/albums/{album_id}", response=PhotoAlbumDetailOut)
def update_album(request: HttpRequest, album_id: int, payload: PhotoAlbumIn) -> PhotoAlbumDetailOut:
    user: Member = request.user  # type: ignore[assignment]
    if not can_manage_gallery(user):
        raise HttpError(403, "Du har inte behörighet att redigera fotoalbum.")
    album = get_object_or_404(PhotoAlbum, pk=album_id)
    if not payload.title.strip():
        raise HttpError(400, "Titel krävs.")
    album.title = payload.title.strip()
    album.description = payload.description.strip()
    album.event = get_object_or_404(Event, pk=payload.event_id) if payload.event_id else None
    album.tour_group = (
        get_object_or_404(Group, pk=payload.tour_group_id) if payload.tour_group_id else None
    )
    album.save()
    return _serialize_album_detail(album, user)


@router.delete("/albums/{album_id}", response=MessageOut)
def delete_album(request: HttpRequest, album_id: int) -> MessageOut:
    user: Member = request.user  # type: ignore[assignment]
    if not can_manage_gallery(user):
        raise HttpError(403, "Du har inte behörighet att ta bort fotoalbum.")
    album = get_object_or_404(PhotoAlbum, pk=album_id)
    album.delete()
    return MessageOut(detail="Albumet har tagits bort.")


@router.post("/albums/{album_id}/photos", response=PhotoAlbumDetailOut)
def upload_photos(
    request: HttpRequest,
    album_id: int,
    files: list[UploadedFile] = File(...),  # noqa: B008
    caption: str = Form(""),
) -> PhotoAlbumDetailOut:
    """Upload one or more Pillow-sanitized photos into an album."""
    user: Member = request.user  # type: ignore[assignment]
    if user.membership_status == MembershipStatus.FRIEND and not can_manage_gallery(user):
        raise HttpError(403, "Du har inte behörighet att ladda upp foton.")
    album = get_object_or_404(
        PhotoAlbum.objects.select_related("event").prefetch_related("event__audience_groups"),
        pk=album_id,
    )
    if album.event is not None and not can_view_event(
        user, album.event, get_request_resolver(request)
    ):
        raise HttpError(404, "Albumet hittades inte.")
    if not files:
        raise HttpError(400, "Välj minst en bildfil att ladda upp.")
    if len(files) > 20:
        raise HttpError(400, "Högst 20 bilder kan laddas upp åt gången.")

    sanitized_files = []
    for f in files:
        try:
            sanitized_files.append(
                sanitize_uploaded_image(f, MAX_GALLERY_PHOTO_BYTES, max_dimension=2400)
            )
        except ValueError as exc:
            raise HttpError(400, str(exc)) from exc

    first_created: Photo | None = None
    for clean_file in sanitized_files:
        photo = Photo.objects.create(
            album=album,
            image=clean_file,
            caption=caption.strip(),
            uploaded_by=user,
        )
        if first_created is None:
            first_created = photo

    if album.cover_photo_id is None and first_created is not None:
        album.cover_photo = first_created
        album.save(update_fields=["cover_photo"])

    return _serialize_album_detail(album, user)


@router.post("/albums/{album_id}/cover/{photo_id}", response=PhotoAlbumDetailOut)
def set_cover_photo(request: HttpRequest, album_id: int, photo_id: int) -> PhotoAlbumDetailOut:
    user: Member = request.user  # type: ignore[assignment]
    if not can_manage_gallery(user):
        raise HttpError(403, "Du har inte behörighet att byta omslagsbild.")
    album = get_object_or_404(PhotoAlbum, pk=album_id)
    photo = get_object_or_404(Photo, pk=photo_id, album=album)
    album.cover_photo = photo
    album.save(update_fields=["cover_photo"])
    return _serialize_album_detail(album, user)


@router.delete("/photos/{photo_id}", response=MessageOut)
def delete_photo(request: HttpRequest, photo_id: int) -> MessageOut:
    user: Member = request.user  # type: ignore[assignment]
    photo = get_object_or_404(Photo.objects.select_related("album"), pk=photo_id)
    if not (can_manage_gallery(user) or photo.uploaded_by_id == user.pk):
        raise HttpError(403, "Du har inte behörighet att ta bort denna bild.")
    album = photo.album
    if album.cover_photo_id == photo.pk:
        album.cover_photo = album.photos.exclude(pk=photo.pk).first()
        album.save(update_fields=["cover_photo"])
    photo.delete()
    return MessageOut(detail="Bilden har tagits bort.")
