from __future__ import annotations

from datetime import date

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q
from django.utils import timezone


def extract_local_part(address: str) -> str:
    """Return normalized lowercase local-part (before @) of an email address."""
    cleaned = address.strip().lower()
    if "@" in cleaned:
        return cleaned.split("@", 1)[0].strip()
    return cleaned


def _validate_unique_local_parts(
    addresses: list[str],
    *,
    exclude_role_pk: int | None = None,
    exclude_group_pk: int | None = None,
) -> None:
    """Ensure no two Roles or Groups share the same mailing-list local-part."""
    local_parts = [extract_local_part(addr) for addr in addresses if addr.strip()]
    if not local_parts:
        return
    if len(local_parts) != len(set(local_parts)):
        raise ValidationError("E-postadresserna innehåller duplicerade lokalnamn.")

    for role in Role.objects.exclude(pk=exclude_role_pk).exclude(email_address=""):
        if extract_local_part(role.email_address) in local_parts:
            raise ValidationError(
                f"E-postadressen krockar med rollen '{role.name}' ({role.email_address})."
            )

    for group in Group.objects.exclude(pk=exclude_group_pk):
        existing = [group.email_address, *group.alias_list]
        for addr in existing:
            if addr and extract_local_part(addr) in local_parts:
                raise ValidationError(
                    f"E-postadressen krockar med gruppen '{group.name}' ({addr})."
                )


class RoleCategory(models.TextChoices):
    ELECTED = "elected", "Vald funktionär"
    PROJECT = "project", "Projektroll"
    TECHNICAL = "technical", "Teknisk roll"
    OTHER = "other", "Övrig"


class Organ(models.TextChoices):
    STYRELSE = "styrelse", "Styrelse (ST)"
    VU = "vu", "Verkställande utskott (VU)"
    MUSIKUTSKOTT = "musikutskott", "Musikutskott (MU)"
    INTAGNINGSNAMND = "intagningsnamnd", "Intagningsnämnd (IN)"
    PMG = "pmg", "Profil- och marknadsföringsgrupp (PMG)"
    KLUBBMASTERI = "klubbmasteri", "Klubbmästeri (KMI)"
    WEBBGRUPP = "webbgrupp", "Webbgrupp (WG)"
    SPONSGRUPP = "sponsgrupp", "Sponsgruppen (SG)"
    FRISTAENDE = "fristaende", "Fristående funktionärer"
    VALBEREDNING = "valberedning", "Valberedning (VB)"
    REVISORER = "revisorer", "Revisorer (R)"


class Role(models.Model):
    """A time-boundable office or position held by members (e.g. Webbmästare)."""

    legacy_id = models.PositiveIntegerField(
        unique=True,
        null=True,
        blank=True,
        verbose_name="Äldre ID",
    )
    name = models.CharField(max_length=80, unique=True, verbose_name="Namn")
    slug = models.SlugField(max_length=80, unique=True, verbose_name="Slug")
    short_code = models.CharField(max_length=12, blank=True, verbose_name="Förkortning")
    category = models.CharField(
        max_length=20,
        choices=RoleCategory.choices,
        default=RoleCategory.ELECTED,
        verbose_name="Kategori",
    )
    primary_organ = models.CharField(
        max_length=30,
        choices=Organ.choices,
        blank=True,
        db_index=True,
        verbose_name="Huvudorgan",
    )
    expected_seats = models.PositiveSmallIntegerField(
        default=1,
        verbose_name="Förväntat antal platser",
        help_text="0 för valfria eller projektbaserade poster.",
    )
    is_active_role = models.BooleanField(
        default=True,
        verbose_name="Aktiv post",
        help_text="Avmarkera för historiska/nedlagda poster.",
    )
    vu_contact = models.CharField(
        max_length=80,
        blank=True,
        verbose_name="Kontaktperson i VU",
    )
    email_address = models.EmailField(
        blank=True,
        verbose_name="E-postadress",
        help_text="T.ex. ordforande@lkss.se.",
    )
    description = models.TextField(blank=True, verbose_name="Beskrivning")
    sort_order = models.PositiveIntegerField(default=100, verbose_name="Sorteringsordning")

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name = "Roll"
        verbose_name_plural = "Roller"

    def __str__(self) -> str:
        return self.name

    def clean(self) -> None:
        super().clean()
        self.email_address = self.email_address.strip().lower()
        if self.email_address:
            _validate_unique_local_parts(
                [self.email_address],
                exclude_role_pk=self.pk,
            )


class RoleAssignmentQuerySet(models.QuerySet["RoleAssignment"]):
    def active(self, on_date: date | None = None) -> RoleAssignmentQuerySet:
        target = on_date or timezone.localdate()
        return self.filter(
            Q(start_date__isnull=True) | Q(start_date__lte=target),
            Q(end_date__isnull=True) | Q(end_date__gte=target),
        )

    def historical(self, on_date: date | None = None) -> RoleAssignmentQuerySet:
        target = on_date or timezone.localdate()
        return self.filter(end_date__lt=target)


class RoleAssignment(models.Model):
    """Time-bounded assignment of a Member to a Role."""

    member = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="role_assignments",
        verbose_name="Medlem",
    )
    role = models.ForeignKey(
        Role,
        on_delete=models.CASCADE,
        related_name="assignments",
        verbose_name="Roll",
    )
    start_date = models.DateField(null=True, blank=True, verbose_name="Tillträdesdatum")
    end_date = models.DateField(null=True, blank=True, verbose_name="Frånträdesdatum")
    note = models.CharField(max_length=200, blank=True, verbose_name="Anteckning")

    objects = RoleAssignmentQuerySet.as_manager()

    class Meta:
        ordering = ["-start_date", "role__sort_order", "role__name"]
        verbose_name = "Rolltilldelning"
        verbose_name_plural = "Rolltilldelningar"
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(end_date__isnull=True)
                    | Q(start_date__isnull=True)
                    | Q(end_date__gte=F("start_date"))
                ),
                name="role_assignment_end_after_start",
            )
        ]

    def __str__(self) -> str:
        return f"{self.member.full_name} — {self.role.name}"


class GroupKind(models.TextChoices):
    MANUAL = "manual", "Manuell grupp"
    TOUR = "tour", "Resa / Turné"
    CONTRACT_CHOIR = "contract_choir", "Avtalskör"
    DERIVED = "derived", "Härledd grupp"


class SystemRule(models.TextChoices):
    KOREN = "koren", "Kören (aktiva sångare & dirigenter)"
    AKTIVA = "aktiva", "Aktiva (Kören + Tjänstlediga + Styrelse)"
    TJANSTLEDIGA = "tjanstlediga", "Tjänstlediga"
    GAMLINGAR = "gamlingar", "Gamlingar"
    HEDERSMEDLEMMAR = "hedersmedlemmar", "Hedersmedlemmar"
    STAMMA_T1 = "stamma_t1", "Stämma T1"
    STAMMA_T2 = "stamma_t2", "Stämma T2"
    STAMMA_B1 = "stamma_b1", "Stämma B1"
    STAMMA_B2 = "stamma_b2", "Stämma B2"
    FRACKTUELLT = "fracktuellt", "Fracktuelltmottagare"


class Group(models.Model):
    """Manual, tour, contract choir, or purely additive derived group."""

    legacy_id = models.PositiveIntegerField(
        unique=True,
        null=True,
        blank=True,
        verbose_name="Äldre ID",
    )
    name = models.CharField(max_length=80, unique=True, verbose_name="Namn")
    slug = models.SlugField(max_length=80, unique=True, verbose_name="Slug")
    kind = models.CharField(
        max_length=20,
        choices=GroupKind.choices,
        default=GroupKind.MANUAL,
        db_index=True,
        verbose_name="Typ",
    )
    system_rule = models.CharField(
        max_length=30,
        choices=SystemRule.choices,
        blank=True,
        verbose_name="Systemregel",
        help_text="Inbyggd beräkning för grundgrupper (t.ex. Kören eller Stämma T1).",
    )
    email_address = models.EmailField(blank=True, verbose_name="E-postadress")
    email_aliases = models.CharField(
        max_length=255,
        blank=True,
        verbose_name="E-postalias",
        help_text="Kommaseparerade extra adresser (t.ex. lihkoren@lihkoren.se).",
    )
    year = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        verbose_name="År",
        help_text="Används för att sortera resor/turnéer kronologiskt.",
    )
    description = models.TextField(blank=True, verbose_name="Beskrivning")
    show_in_matrikel = models.BooleanField(
        default=False,
        verbose_name="Visa i matrikeln",
    )
    sort_order = models.PositiveIntegerField(default=100, verbose_name="Sorteringsordning")

    included_roles = models.ManyToManyField(
        Role,
        blank=True,
        related_name="derived_groups",
        verbose_name="Inkluderade roller",
    )
    included_groups = models.ManyToManyField(
        "self",
        symmetrical=False,
        blank=True,
        related_name="parent_derived_groups",
        verbose_name="Inkluderade grupper",
    )
    members = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        through="GroupMembership",
        related_name="explicit_groups",
        verbose_name="Direkta medlemmar",
    )

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name = "Grupp"
        verbose_name_plural = "Grupper"

    def __str__(self) -> str:
        return self.name

    @property
    def alias_list(self) -> list[str]:
        return [a.strip().lower() for a in self.email_aliases.split(",") if a.strip()]

    def clean(self) -> None:
        super().clean()
        self.email_address = self.email_address.strip().lower()
        self.email_aliases = ", ".join(self.alias_list)
        all_addresses = [self.email_address, *self.alias_list]
        _validate_unique_local_parts(all_addresses, exclude_group_pk=self.pk)


class GroupMembership(models.Model):
    """Explicit membership in a manual, tour, or contract choir group."""

    group = models.ForeignKey(
        Group,
        on_delete=models.CASCADE,
        related_name="memberships",
        verbose_name="Grupp",
    )
    member = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="group_memberships",
        verbose_name="Medlem",
    )
    joined_at = models.DateField(null=True, blank=True, verbose_name="Tillagd datum")
    note = models.CharField(max_length=100, blank=True, verbose_name="Anteckning")

    class Meta:
        verbose_name = "Gruppmedlemskap"
        verbose_name_plural = "Gruppmedlemskap"
        constraints = [
            models.UniqueConstraint(
                fields=["group", "member"],
                name="unique_group_membership",
            )
        ]

    def __str__(self) -> str:
        return f"{self.member.full_name} → {self.group.name}"
