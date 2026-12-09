from datetime import date

import factory
import pytest
from django.contrib.auth.hashers import make_password
from django.core.exceptions import ValidationError
from django.urls import reverse

from members.models import Member, MembershipStatus, MusicumCardType, VoicePart


class MemberFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Member

    first_name = factory.Faker("first_name", locale="sv_SE")
    last_name = factory.Faker("last_name", locale="sv_SE")
    email = factory.Sequence(lambda n: f"medlem{n}@lkss.test")
    password = factory.LazyFunction(lambda: make_password("devpass123"))
    membership_status = MembershipStatus.ACTIVE
    voice_part = VoicePart.T1


@pytest.mark.django_db
def test_member_email_normalization_and_multiple_nulls():
    m1 = MemberFactory(email="  Kalle@LKSS.TEST ")
    assert m1.email == "kalle@lkss.test"

    # Multiple members with blank/null email (e.g. historical/deceased) do not collide
    d1 = MemberFactory(email="", deceased_date=date(2020, 1, 1))
    d2 = MemberFactory(email=None, deceased_date=date(2021, 1, 1))
    assert d1.email is None
    assert d2.email is None
    assert d1.is_active is False
    assert d2.is_active is False


@pytest.mark.django_db
def test_deceased_member_keeps_honorary_status():
    member = MemberFactory(
        email="heders@lkss.test",
        membership_status=MembershipStatus.HONORARY,
        deceased_date=date(2024, 3, 15),
    )
    assert member.is_deceased is True
    assert member.membership_status == MembershipStatus.HONORARY
    assert member.is_active is False


@pytest.mark.django_db
def test_musicum_card_validation_and_helpers():
    no_card = MemberFactory(musicum_card_type=MusicumCardType.NONE)
    assert no_card.has_musicum_card is False

    personal = MemberFactory(musicum_card_type=MusicumCardType.PERSONAL)
    assert personal.has_musicum_card is True

    choir_card = MemberFactory(
        musicum_card_type=MusicumCardType.CHOIR_ISSUED,
        musicum_card_number="LKSS-42",
    )
    choir_card.full_clean()
    assert choir_card.has_musicum_card is True

    invalid = MemberFactory.build(
        musicum_card_type=MusicumCardType.PERSONAL,
        musicum_card_number="LKSS-99",
    )
    with pytest.raises(ValidationError):
        invalid.full_clean()


@pytest.mark.django_db
def test_calendar_token_and_swish_url():
    m1 = MemberFactory(phone_mobile="070-123 45 67")
    m2 = MemberFactory(phone_mobile="")
    assert len(m1.calendar_token) > 16
    assert m1.calendar_token != m2.calendar_token
    assert m1.swish_url == "https://app.swish.nu/1/p/sw/?sw=0701234567&msg=LKSS&edit=msg"
    assert m2.swish_url == ""


@pytest.mark.django_db
def test_login_wall_and_public_routes(client):
    home_res = client.get(reverse("home"))
    assert home_res.status_code == 302
    assert reverse("account_login") in home_res.url

    assert client.get(reverse("account_login")).status_code == 200
    assert client.get(reverse("admin:login")).status_code == 200
    assert client.get(reverse("healthz")).status_code == 200

    # Public signup is disabled (redirects or 200 closed template without signup form)
    signup_res = client.get(reverse("account_signup"))
    assert signup_res.status_code in {200, 302, 403}
    if signup_res.status_code == 200:
        body = signup_res.content.lower()
        assert b"account_signup" not in body or b"st\xc3\xa4ngd" in body or b"closed" in body
