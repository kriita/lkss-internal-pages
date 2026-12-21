from __future__ import annotations

import io

import pytest
from django.core.management import CommandError, call_command
from django.utils import timezone
from PIL import Image

from events.models import Announcement, Event, EventSlot, Registration, SignupMode
from gallery.models import Photo, PhotoAlbum
from groups.models import Group, GroupKind
from members.models import Member


def _write_png(path, color: tuple[int, int, int]) -> None:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color).save(buf, format="PNG")
    path.write_bytes(buf.getvalue())


@pytest.mark.django_db
def test_seed_demo_requires_confirm_demo_and_password_when_debug_false(settings):
    settings.DEBUG = False
    with pytest.raises(CommandError):
        call_command("seed_demo")

    with pytest.raises(CommandError):
        call_command("seed_demo", confirm_demo=True)


@pytest.mark.django_db
def test_seed_demo_full_dataset_idempotent_and_photos_dir(settings, tmp_path):
    settings.DEBUG = False
    settings.MEDIA_ROOT = tmp_path / "media"

    photos_root = tmp_path / "demo_photos"
    (photos_root / "portraits").mkdir(parents=True)
    (photos_root / "albums").mkdir(parents=True)
    _write_png(photos_root / "portraits" / "custom_portrait.png", (10, 20, 30))
    _write_png(photos_root / "albums" / "custom_album.png", (40, 50, 60))

    custom_pw = "vps-feedback-2027!"
    call_command(
        "seed_demo",
        confirm_demo=True,
        password=custom_pw,
        photos_dir=str(photos_root),
    )

    member_count = Member.objects.count()
    event_count = Event.objects.count()
    album_count = PhotoAlbum.objects.count()

    assert member_count >= 65
    assert event_count >= 25
    assert album_count >= 6
    assert Photo.objects.count() >= 24
    assert Announcement.objects.count() >= 6
    assert Group.objects.filter(kind=GroupKind.CONTRACT_CHOIR).count() == 3
    assert Group.objects.filter(kind=GroupKind.TOUR).count() == 5

    # Zero real PII: all populated emails use @lkss.test
    emails = list(Member.objects.exclude(email__isnull=True).values_list("email", flat=True))
    assert emails
    assert all(e.endswith("@lkss.test") for e in emails)

    # All 3 predictable accounts authenticate with custom_pw
    for email in ("webbmaster@lkss.test", "sangare@lkss.test", "gamling@lkss.test"):
        m = Member.objects.get(email=email)
        assert m.check_password(custom_pw)

    # Past + upcoming events, all sjungningar have descriptions, >=2 external-link fester
    now = timezone.now()
    assert Event.objects.filter(start_at__lt=now).count() >= 6
    assert Event.objects.filter(start_at__gte=now).count() >= 18
    sjungningar = Event.objects.filter(event_type__slug="sjungning")
    assert sjungningar.exists()
    assert all(ev.description.strip() for ev in sjungningar)
    assert (
        Event.objects.filter(event_type__slug="fest", signup_mode=SignupMode.EXTERNAL)
        .exclude(external_signup_url="")
        .count()
        >= 2
    )

    # Substitute examples present in both RSVP and SLOTS
    assert Registration.objects.filter(replacing_member__isnull=False).exists()
    assert EventSlot.objects.filter(expected_member__isnull=False, member__isnull=False).exists()

    # Local photos-dir files were imported alongside generated Pillow assets
    assert Member.objects.exclude(photo="").count() >= 30
    assert Member.objects.filter(photo__icontains="custom_portrait").exists()
    assert Photo.objects.filter(image__icontains="custom_album").exists()

    # Second run without --reset must be idempotent
    call_command("seed_demo", confirm_demo=True, password=custom_pw)
    assert Member.objects.count() == member_count
    assert Event.objects.count() == event_count
    assert PhotoAlbum.objects.count() == album_count
