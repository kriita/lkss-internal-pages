from __future__ import annotations

from api.schemas import AnnouncementOut, EventTypeOut, MemberBriefOut
from events.models import Announcement, EventType
from members.models import Member


def serialize_member_brief(member: Member | None) -> MemberBriefOut | None:
    if member is None:
        return None
    return MemberBriefOut(
        id=member.pk,
        full_name=member.full_name,
        first_name=member.first_name,
        last_name=member.last_name,
        nickname=member.nickname,
        voice_part=member.voice_part,
        voice_part_display=member.get_voice_part_display() if member.voice_part else "",
        photo_url=member.photo.url if member.photo else None,
        is_deceased=member.is_deceased,
    )


def serialize_event_type(et: EventType) -> EventTypeOut:
    return EventTypeOut(id=et.pk, name=et.name, slug=et.slug, color=et.color)


def serialize_announcement(post: Announcement) -> AnnouncementOut:
    return AnnouncementOut(
        id=post.pk,
        title=post.title,
        body=post.body,
        is_pinned=post.is_pinned,
        author=serialize_member_brief(post.author),
        created_at=post.created_at,
        updated_at=post.updated_at,
    )
