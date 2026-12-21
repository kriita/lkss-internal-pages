import pytest
from django.core.management import CommandError, call_command

from events.models import Event, Reglist, SignupMode
from gallery.models import Photo, PhotoAlbum
from groups.models import Group, Role
from members.models import Member


@pytest.mark.django_db
def test_seed_dev_refuses_when_debug_false(settings):
    settings.DEBUG = False
    with pytest.raises(CommandError):
        call_command("seed_dev")


@pytest.mark.django_db
def test_seed_dev_is_idempotent_and_resettable(settings, tmp_path):
    settings.DEBUG = True
    settings.MEDIA_ROOT = tmp_path
    call_command("seed_dev")

    member_count = Member.objects.count()
    role_count = Role.objects.count()
    group_count = Group.objects.count()
    event_count = Event.objects.count()
    reglist_count = Reglist.objects.count()

    assert member_count >= 45
    assert role_count >= 15
    assert group_count >= 18
    assert event_count >= 5
    assert reglist_count >= 4
    assert PhotoAlbum.objects.count() == 3
    assert Photo.objects.count() >= 9
    assert Member.objects.exclude(photo="").count() >= 6
    assert Member.objects.filter(email="webbmaster@lkss.test", is_superuser=True).exists()
    assert Member.objects.filter(deceased_date__isnull=False, is_active=False).count() == 2

    sjungningar = Event.objects.filter(event_type__slug="sjungning")
    assert sjungningar.exists()
    assert all(ev.description.strip() for ev in sjungningar)
    assert (
        Event.objects.filter(
            event_type__slug="fest",
            signup_mode=SignupMode.EXTERNAL,
        )
        .exclude(external_signup_url="")
        .exists()
    )

    # Second run without --reset must not duplicate records
    call_command("seed_dev")
    assert Member.objects.count() == member_count
    assert Role.objects.count() == role_count
    assert Group.objects.count() == group_count
    assert Event.objects.count() == event_count

    # --reset cleanly rebuilds the exact same dataset
    call_command("seed_dev", reset=True)
    assert Member.objects.count() == member_count
