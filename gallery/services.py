from __future__ import annotations

from typing import Any

from PIL import Image, UnidentifiedImageError

from groups.services import member_in_group
from members.models import Member

MAX_GALLERY_PHOTO_BYTES = 8 * 1024 * 1024  # 8 MB
MAX_PORTRAIT_BYTES = 5 * 1024 * 1024  # 5 MB


def can_manage_gallery(member: Member) -> bool:
    """Return True if member can create/edit/delete albums and manage gallery photos."""
    return (
        member.is_superuser
        or member.is_staff
        or member_in_group(member, "profil-och-marknadsforingsgrupp")
        or member_in_group(member, "styrelse")
        or member_in_group(member, "webbgrupp")
    )


def validate_uploaded_image(uploaded_file: Any, max_bytes: int = MAX_GALLERY_PHOTO_BYTES) -> None:
    """Verify uploaded file is a valid image within size limits."""
    size = getattr(uploaded_file, "size", 0)
    if size <= 0 or size > max_bytes:
        max_mb = max_bytes // (1024 * 1024)
        raise ValueError(f"Bilden måste vara mellan 1 byte och {max_mb} MB.")

    try:
        img = Image.open(uploaded_file)
        img.verify()
    except (UnidentifiedImageError, OSError, SyntaxError) as exc:
        raise ValueError("Filen är inte en giltig bild (PNG, JPEG eller WebP).") from exc
    finally:
        if hasattr(uploaded_file, "seek"):
            uploaded_file.seek(0)
