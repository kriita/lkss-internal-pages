from __future__ import annotations

import re
import secrets
from urllib.parse import quote

from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin
from django.core.exceptions import ValidationError
from django.db import models

from members.managers import MemberManager, normalize_member_email


def generate_calendar_token() -> str:
    """Generate a URL-safe token for per-user .ics calendar subscriptions."""
    return secrets.token_urlsafe(24)


class MembershipStatus(models.TextChoices):
    ACTIVE = "active", "Aktiv"
    ON_LEAVE = "on_leave", "Tjänstledig"
    ALUMNUS = "alumnus", "Gamling"
    HONORARY = "honorary", "Hedersmedlem"
    FRIEND = "friend", "Lihkörens Vänner"


class VoicePart(models.TextChoices):
    T1 = "T1", "Förstatenor (T1)"
    T2 = "T2", "Andratenor (T2)"
    B1 = "B1", "Förstabas (B1)"
    B2 = "B2", "Andrabas (B2)"
    DIR = "DIR", "Dirigent"


class ContactMethod(models.TextChoices):
    EMAIL = "email", "E-post"
    PAPER = "paper", "Papper & e-post"
    NONE = "none", "Ingen"


class MusicumCardType(models.TextChoices):
    NONE = "none", "Inget kort"
    PERSONAL = "personal", "Eget kort"
    CHOIR_ISSUED = "choir_issued", "Körkort (utlånat av kören)"


class Member(AbstractBaseUser, PermissionsMixin):
    """Choir member and portal user account."""

    legacy_id = models.PositiveIntegerField(
        unique=True,
        null=True,
        blank=True,
        verbose_name="Äldre ID",
    )
    legacy_username = models.CharField(
        max_length=50,
        blank=True,
        verbose_name="Äldre användarnamn",
    )
    email = models.EmailField(
        unique=True,
        null=True,
        blank=True,
        verbose_name="E-postadress",
    )
    is_active = models.BooleanField(
        default=True,
        verbose_name="Kan logga in",
    )
    is_staff = models.BooleanField(
        default=False,
        verbose_name="Adminbehörighet",
    )

    first_name = models.CharField(max_length=50, verbose_name="Förnamn")
    last_name = models.CharField(max_length=50, verbose_name="Efternamn")
    nickname = models.CharField(max_length=50, blank=True, verbose_name="Smeknamn")
    title = models.CharField(max_length=50, blank=True, verbose_name="Titel")
    photo = models.ImageField(
        upload_to="member_photos/",
        blank=True,
        verbose_name="Porträttfoto",
    )

    membership_status = models.CharField(
        max_length=20,
        choices=MembershipStatus.choices,
        default=MembershipStatus.ACTIVE,
        db_index=True,
        verbose_name="Medlemsstatus",
    )
    voice_part = models.CharField(
        max_length=10,
        choices=VoicePart.choices,
        blank=True,
        db_index=True,
        verbose_name="Stämma",
    )
    start_term = models.CharField(
        max_length=10,
        blank=True,
        verbose_name="Starttermin",
        help_text="T.ex. 2024h eller 1997v.",
    )
    member_date = models.DateField(null=True, blank=True, verbose_name="Invalsdatum")
    quit_date = models.DateField(null=True, blank=True, verbose_name="Utträdesdatum")
    deceased_date = models.DateField(null=True, blank=True, verbose_name="Avliden datum")
    binder_number = models.PositiveIntegerField(
        null=True,
        blank=True,
        verbose_name="Pärmnummer",
    )
    personal_number = models.CharField(
        max_length=15,
        blank=True,
        verbose_name="Personnummer",
        help_text="Endast synligt för medlemmen själv och administratörer.",
    )

    phone_mobile = models.CharField(max_length=50, blank=True, verbose_name="Mobiltelefon")
    phone_home = models.CharField(max_length=50, blank=True, verbose_name="Hemtelefon")
    phone_work = models.CharField(max_length=50, blank=True, verbose_name="Arbetstelefon")
    address_line1 = models.CharField(max_length=100, blank=True, verbose_name="Adressrad 1")
    address_line2 = models.CharField(max_length=100, blank=True, verbose_name="Adressrad 2")
    postal_address = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="Postnummer och ort",
    )
    country = models.CharField(
        max_length=50,
        blank=True,
        default="Sverige",
        verbose_name="Land",
    )
    company = models.CharField(max_length=100, blank=True, verbose_name="Företag / Lärosäte")
    website = models.URLField(max_length=200, blank=True, verbose_name="Webbplats")

    contact_method = models.CharField(
        max_length=10,
        choices=ContactMethod.choices,
        default=ContactMethod.EMAIL,
        verbose_name="Kontaktmetod",
    )
    receives_fracktuellt = models.BooleanField(
        default=True,
        verbose_name="Mottar Fracktuellt",
    )
    musicum_card_type = models.CharField(
        max_length=20,
        choices=MusicumCardType.choices,
        default=MusicumCardType.NONE,
        verbose_name="Passerkort till Musicum",
    )
    musicum_card_number = models.CharField(
        max_length=50,
        blank=True,
        verbose_name="Kortnummer (körkort)",
        help_text="Anges endast när kören har lånat ut ett passerkort.",
    )

    wont_eat = models.CharField(
        max_length=200,
        blank=True,
        verbose_name="Allergier / Specialkost",
    )
    notable_skills = models.TextField(blank=True, verbose_name="Särskilda färdigheter")
    bio = models.TextField(blank=True, verbose_name="Övrig information")

    calendar_token = models.CharField(
        max_length=64,
        unique=True,
        default=generate_calendar_token,
        verbose_name="Kalendertoken",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = MemberManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["first_name", "last_name"]

    class Meta:
        ordering = ["last_name", "first_name"]
        verbose_name = "Medlem"
        verbose_name_plural = "Medlemmar"

    def __str__(self) -> str:
        name = self.full_name or self.email or f"Medlem #{self.pk}"
        if self.voice_part:
            return f"{name} ({self.voice_part})"
        return name

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    @property
    def is_deceased(self) -> bool:
        return self.deceased_date is not None

    @property
    def has_musicum_card(self) -> bool:
        return self.musicum_card_type != MusicumCardType.NONE

    @property
    def swish_url(self) -> str:
        digits = re.sub(r"\D", "", self.phone_mobile)
        if not digits:
            return ""
        return f"https://app.swish.nu/1/p/sw/?sw={quote(digits)}&msg=LKSS&edit=msg"

    def clean(self) -> None:
        super().clean()
        self.email = normalize_member_email(self.email)
        self.musicum_card_number = self.musicum_card_number.strip()
        if self.musicum_card_type != MusicumCardType.CHOIR_ISSUED and self.musicum_card_number:
            raise ValidationError(
                {"musicum_card_number": ("Kortnummer kan bara anges när korttyp är körkort.")}
            )

    def save(self, *args: object, **kwargs: object) -> None:
        self.email = normalize_member_email(self.email)
        if self.musicum_card_type != MusicumCardType.CHOIR_ISSUED:
            self.musicum_card_number = ""
        if self.deceased_date is not None or self.email is None:
            self.is_active = False
        super().save(*args, **kwargs)
