from __future__ import annotations

from datetime import date

from django.conf import settings
from django.db import models
from django.db.models import F, Q

from groups.services import resolve_group_member_ids
from members.models import Member, VoicePart


class EventType(models.Model):
    """Category for calendar events (Rep, Konsert, Alumnevent, Övrigt)."""

    legacy_id = models.PositiveIntegerField(
        unique=True,
        null=True,
        blank=True,
        verbose_name="Äldre ID",
    )
    name = models.CharField(max_length=80, unique=True, verbose_name="Namn")
    slug = models.SlugField(max_length=80, unique=True, verbose_name="Slug")
    color = models.CharField(max_length=20, default="slate", verbose_name="Färgkod")

    class Meta:
        ordering = ["name"]
        verbose_name = "Händelsetyp"
        verbose_name_plural = "Händelsetyper"

    def __str__(self) -> str:
        return self.name


class EventVisibility(models.TextChoices):
    ALL_MEMBERS = "all_members", "Alla inloggade"
    GROUPS = "groups", "Specifika grupper"


class Event(models.Model):
    """Calendar event with optional audience targeting and attached reglists."""

    legacy_id = models.PositiveIntegerField(
        unique=True,
        null=True,
        blank=True,
        verbose_name="Äldre ID",
    )
    title = models.CharField(max_length=200, verbose_name="Titel")
    description = models.TextField(blank=True, verbose_name="Beskrivning")
    event_type = models.ForeignKey(
        EventType,
        on_delete=models.PROTECT,
        related_name="events",
        verbose_name="Typ",
    )
    start_at = models.DateTimeField(db_index=True, verbose_name="Starttid")
    end_at = models.DateTimeField(verbose_name="Sluttid")
    is_all_day = models.BooleanField(default=False, verbose_name="Heldag")
    location = models.CharField(max_length=200, blank=True, verbose_name="Plats")
    visibility = models.CharField(
        max_length=20,
        choices=EventVisibility.choices,
        default=EventVisibility.ALL_MEMBERS,
        verbose_name="Synlighet",
    )
    audience_groups = models.ManyToManyField(
        "groups.Group",
        blank=True,
        related_name="visible_events",
        verbose_name="Målgrupper",
    )
    ical_sequence = models.PositiveIntegerField(default=0, verbose_name="iCal-sekvensnummer")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_events",
        verbose_name="Skapad av",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["start_at"]
        verbose_name = "Händelse"
        verbose_name_plural = "Händelser"
        constraints = [
            models.CheckConstraint(
                condition=Q(end_at__gte=F("start_at")),
                name="event_end_after_start",
            )
        ]

    def __str__(self) -> str:
        return f"{self.title} ({self.start_at:%Y-%m-%d})"


class Reglist(models.Model):
    """Signup list, usually attached directly to an Event."""

    legacy_id = models.PositiveIntegerField(
        unique=True,
        null=True,
        blank=True,
        verbose_name="Äldre ID",
    )
    event = models.ForeignKey(
        Event,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="reglists",
        verbose_name="Händelse",
    )
    name = models.CharField(max_length=200, verbose_name="Namn")
    description = models.TextField(blank=True, verbose_name="Beskrivning")
    deadline = models.DateTimeField(null=True, blank=True, verbose_name="Sista anmälningsdag")
    comment_label = models.CharField(
        max_length=80,
        default="Kommentar",
        blank=True,
        verbose_name="Rubrik för kommentar",
    )
    admin_group = models.ForeignKey(
        "groups.Group",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="administered_reglists",
        verbose_name="Administratörsgrupp",
    )
    last_reminded_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Senast påmind",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["deadline", "name"]
        verbose_name = "Anmälningslista"
        verbose_name_plural = "Anmälningslistor"

    def __str__(self) -> str:
        return self.name

    def voice_part_summary(self, on_date: date | None = None) -> dict[str, dict[str, int]]:
        """Return RSVP counts per voice part plus unanswered expected members."""
        parts = [VoicePart.T1, VoicePart.T2, VoicePart.B1, VoicePart.B2, VoicePart.DIR, "other"]
        summary: dict[str, dict[str, int]] = {
            part: {"yes": 0, "no": 0, "maybe": 0, "unanswered": 0} for part in parts
        }

        registrations = self.registrations.select_related("member")
        responded_ids: set[int] = set()
        for reg in registrations:
            responded_ids.add(reg.member_id)
            part = reg.member.voice_part if reg.member.voice_part in summary else "other"
            if reg.status in summary[part]:
                summary[part][reg.status] += 1

        expected_member_ids: set[int] = set()
        for target in self.target_groups.filter(expected=True).select_related("group"):
            expected_member_ids |= resolve_group_member_ids(target.group, on_date=on_date)

        unanswered_ids = expected_member_ids - responded_ids
        if unanswered_ids:
            for voice_part in Member.objects.filter(
                id__in=unanswered_ids,
                deceased_date__isnull=True,
            ).values_list("voice_part", flat=True):
                part = voice_part if voice_part in summary else "other"
                summary[part]["unanswered"] += 1

        return summary


class ReglistTargetGroup(models.Model):
    """Groups invited or expected to respond to a Reglist."""

    reglist = models.ForeignKey(
        Reglist,
        on_delete=models.CASCADE,
        related_name="target_groups",
        verbose_name="Anmälningslista",
    )
    group = models.ForeignKey(
        "groups.Group",
        on_delete=models.CASCADE,
        related_name="reglist_targets",
        verbose_name="Grupp",
    )
    expected = models.BooleanField(default=True, verbose_name="Förväntas svara")

    class Meta:
        verbose_name = "Målgrupp för anmälan"
        verbose_name_plural = "Målgrupper för anmälan"
        constraints = [
            models.UniqueConstraint(
                fields=["reglist", "group"],
                name="unique_reglist_target_group",
            )
        ]

    def __str__(self) -> str:
        return f"{self.reglist.name} → {self.group.name}"


class RegistrationStatus(models.TextChoices):
    YES = "yes", "Kommer"
    NO = "no", "Kan inte"
    MAYBE = "maybe", "Kanske"


class Registration(models.Model):
    """A member's RSVP response on a Reglist."""

    reglist = models.ForeignKey(
        Reglist,
        on_delete=models.CASCADE,
        related_name="registrations",
        verbose_name="Anmälningslista",
    )
    member = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="registrations",
        verbose_name="Medlem",
    )
    status = models.CharField(
        max_length=10,
        choices=RegistrationStatus.choices,
        verbose_name="Svar",
    )
    comment = models.TextField(blank=True, verbose_name="Kommentar")
    responded_at = models.DateTimeField(auto_now=True, verbose_name="Svarstid")

    class Meta:
        ordering = ["member__last_name", "member__first_name"]
        verbose_name = "Anmälan"
        verbose_name_plural = "Anmälningar"
        constraints = [
            models.UniqueConstraint(
                fields=["reglist", "member"],
                name="unique_reglist_registration",
            )
        ]

    def __str__(self) -> str:
        return f"{self.member.full_name}: {self.get_status_display()}"
