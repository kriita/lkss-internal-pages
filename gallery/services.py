from __future__ import annotations

import io
import uuid
from typing import Any

from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

from groups.services import GroupResolver, member_in_group
from members.models import Member

MAX_GALLERY_PHOTO_BYTES = 8 * 1024 * 1024  # 8 MB
MAX_PORTRAIT_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_IMAGE_PIXELS = 25_000_000
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}


def can_manage_gallery(member: Member, resolver: GroupResolver | None = None) -> bool:
    """Return True if member can create/edit/delete albums and manage gallery photos."""
    if member.is_superuser or member.is_staff:
        return True
    slugs = ("profil-och-marknadsforingsgrupp", "styrelse", "webbgrupp")
    if resolver is not None:
        return resolver.member_in_any_slug(member.pk, slugs)
    return (
        member_in_group(member, "profil-och-marknadsforingsgrupp")
        or member_in_group(member, "styrelse")
        or member_in_group(member, "webbgrupp")
    )


def validate_uploaded_image(uploaded_file: Any, max_bytes: int = MAX_GALLERY_PHOTO_BYTES) -> None:
    """Verify uploaded file is a valid PNG/JPEG/WebP image within byte and pixel limits."""
    size = getattr(uploaded_file, "size", 0)
    if size <= 0 or size > max_bytes:
        max_mb = max_bytes // (1024 * 1024)
        raise ValueError(f"Bilden måste vara mellan 1 byte och {max_mb} MB.")

    try:
        with Image.open(uploaded_file) as img:
            if img.format not in ALLOWED_IMAGE_FORMATS:
                raise ValueError("Filen måste vara PNG, JPEG eller WebP.")
            if img.width * img.height > MAX_IMAGE_PIXELS:
                raise ValueError("Bilden har för hög upplösning (max 25 MP).")
            img.verify()
    except ValueError:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError("Filen är inte en giltig bild (PNG, JPEG eller WebP).") from exc
    finally:
        if hasattr(uploaded_file, "seek"):
            uploaded_file.seek(0)


def sanitize_uploaded_image(
    uploaded_file: Any,
    max_bytes: int = MAX_GALLERY_PHOTO_BYTES,
    max_dimension: int = 2400,
) -> ContentFile:
    """Validate, EXIF-transpose, strip metadata, resize, and re-encode image as WebP."""
    validate_uploaded_image(uploaded_file, max_bytes=max_bytes)

    try:
        with Image.open(uploaded_file) as img:
            transposed = ImageOps.exif_transpose(img)
            if transposed.mode in ("RGBA", "LA", "P"):
                clean_img = transposed.convert("RGBA")
            else:
                clean_img = transposed.convert("RGB")
            clean_img.thumbnail((max_dimension, max_dimension), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            clean_img.save(buf, format="WEBP", quality=88, method=6)
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError("Kunde inte bearbeta bildfilen.") from exc
    finally:
        if hasattr(uploaded_file, "seek"):
            uploaded_file.seek(0)

    return ContentFile(buf.getvalue(), name=f"{uuid.uuid4().hex}.webp")
