from __future__ import annotations

from django import forms
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator

from events.models import (
    Announcement,
    Event,
    EventSlot,
    EventVisibility,
    RegistrationStatus,
    Reglist,
    ReglistTargetGroup,
    SignupMode,
)
from events.services import snapshot_reglist_invitees
from groups.models import Group, GroupKind
from groups.services import resolve_group_members
from members.models import Member, VoicePart

INPUT_CLASS = "lkss-input"
CHECKBOX_CLASS = (
    "h-4 w-4 rounded border-[#d6cebc] text-[#132238] focus:ring-[#132238] "
    "dark:border-[#334055] dark:text-[#d4aa48] dark:focus:ring-[#e3bf66]"
)
DATETIME_FORMATS = ["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"]


class EventWithSignupForm(forms.ModelForm):
    """Event creation/editing form supporting RSVP reglists and Sjungning voice slots."""

    enable_signup = forms.BooleanField(
        required=False,
        label="Aktivera anmälan",
    )
    signup_deadline = forms.DateTimeField(
        required=False,
        label="Sista anmälningsdag",
        input_formats=DATETIME_FORMATS,
        widget=forms.DateTimeInput(
            format="%Y-%m-%dT%H:%M",
            attrs={"type": "datetime-local"},
        ),
    )
    signup_comment_label = forms.CharField(
        required=False,
        max_length=80,
        initial="Kommentar",
        label="Rubrik för kommentar",
    )
    signup_target_groups = forms.ModelMultipleChoiceField(
        queryset=Group.objects.all().order_by("sort_order", "name"),
        required=False,
        label="Grupper som förväntas svara",
    )

    # Sjungning voice slot counts
    slots_t1 = forms.IntegerField(min_value=0, max_value=30, required=False, initial=2, label="T1")
    slots_t2 = forms.IntegerField(min_value=0, max_value=30, required=False, initial=2, label="T2")
    slots_b1 = forms.IntegerField(min_value=0, max_value=30, required=False, initial=2, label="B1")
    slots_b2 = forms.IntegerField(min_value=0, max_value=30, required=False, initial=2, label="B2")
    slots_dir = forms.IntegerField(
        min_value=0, max_value=10, required=False, initial=0, label="Dir"
    )
    slots_contract_group = forms.ModelChoiceField(
        queryset=Group.objects.filter(kind=GroupKind.CONTRACT_CHOIR).order_by("sort_order", "name"),
        required=False,
        label="Bemannas av avtalskör (valfritt)",
    )

    class Meta:
        model = Event
        fields = (
            "title",
            "event_type",
            "start_at",
            "end_at",
            "is_all_day",
            "location",
            "description",
            "visibility",
            "audience_groups",
            "tour_group",
            "signup_mode",
            "external_signup_url",
        )
        widgets = {
            "start_at": forms.DateTimeInput(
                format="%Y-%m-%dT%H:%M",
                attrs={"type": "datetime-local"},
            ),
            "end_at": forms.DateTimeInput(
                format="%Y-%m-%dT%H:%M",
                attrs={"type": "datetime-local"},
            ),
            "description": forms.Textarea(attrs={"rows": 4}),
            "audience_groups": forms.SelectMultiple(attrs={"size": 5}),
            "external_signup_url": forms.URLInput(
                attrs={"placeholder": "https://docs.google.com/forms/..."}
            ),
        }

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        self.fields["start_at"].input_formats = DATETIME_FORMATS
        self.fields["end_at"].input_formats = DATETIME_FORMATS
        self.fields["audience_groups"].queryset = Group.objects.all().order_by("sort_order", "name")
        self.fields["tour_group"].queryset = Group.objects.filter(kind=GroupKind.TOUR).order_by(
            "-year", "name"
        )
        self.fields["signup_mode"].required = False

        primary_reglist: Reglist | None = None
        if self.instance and self.instance.pk:
            primary_reglist = self.instance.reglists.order_by("pk").first()
            if self.instance.signup_mode == SignupMode.SLOTS:
                slots = list(self.instance.slots.all())
                self.fields["slots_t1"].initial = sum(
                    1 for s in slots if s.voice_part == VoicePart.T1
                )
                self.fields["slots_t2"].initial = sum(
                    1 for s in slots if s.voice_part == VoicePart.T2
                )
                self.fields["slots_b1"].initial = sum(
                    1 for s in slots if s.voice_part == VoicePart.B1
                )
                self.fields["slots_b2"].initial = sum(
                    1 for s in slots if s.voice_part == VoicePart.B2
                )
                self.fields["slots_dir"].initial = sum(
                    1 for s in slots if s.voice_part == VoicePart.DIR
                )

        if primary_reglist is not None:
            self.fields["enable_signup"].initial = True
            self.fields["signup_deadline"].initial = primary_reglist.deadline
            self.fields["signup_comment_label"].initial = (
                primary_reglist.comment_label or "Kommentar"
            )
            self.fields["signup_target_groups"].initial = list(
                primary_reglist.target_groups.filter(expected=True).values_list(
                    "group_id", flat=True
                )
            )
        elif not (self.instance and self.instance.pk):
            koren = Group.objects.filter(slug="koren").first()
            if koren is not None:
                self.fields["signup_target_groups"].initial = [koren.pk]

        for field in self.fields.values():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs.setdefault("class", CHECKBOX_CLASS)
            else:
                field.widget.attrs.setdefault("class", INPUT_CLASS)

    def clean(self) -> dict[str, object]:
        cleaned = super().clean()
        start_at = cleaned.get("start_at")
        end_at = cleaned.get("end_at")
        if start_at and end_at and end_at < start_at:
            self.add_error("end_at", ValidationError("Sluttiden måste vara efter starttiden."))

        visibility = cleaned.get("visibility")
        audience_groups = cleaned.get("audience_groups")
        if visibility == EventVisibility.GROUPS and not audience_groups:
            self.add_error(
                "audience_groups",
                ValidationError("Välj minst en målgrupp när synlighet är begränsad."),
            )

        mode = cleaned.get("signup_mode")
        if not mode:
            mode = SignupMode.RSVP if cleaned.get("enable_signup") else SignupMode.NONE
            cleaned["signup_mode"] = mode
        elif mode == SignupMode.NONE and cleaned.get("enable_signup"):
            cleaned["signup_mode"] = SignupMode.RSVP
            mode = SignupMode.RSVP

        external_url = str(cleaned.get("external_signup_url") or "").strip()
        if mode == SignupMode.EXTERNAL:
            if not external_url:
                self.add_error(
                    "external_signup_url",
                    ValidationError("Ange en giltig anmälningslänk (http:// eller https://)."),
                )
            else:
                try:
                    URLValidator(schemes=["http", "https"])(external_url)
                except ValidationError:
                    self.add_error(
                        "external_signup_url",
                        ValidationError("Ange en giltig anmälningslänk (http:// eller https://)."),
                    )
            cleaned["external_signup_url"] = external_url
        else:
            cleaned["external_signup_url"] = ""
        return cleaned

    def save_with_reglist(self, user: Member) -> Event:
        """Save the Event (bumping ical_sequence on schedule/location edits) and sync signups."""
        is_new = self.instance.pk is None
        if not is_new:
            original = Event.objects.get(pk=self.instance.pk)
            if any(
                [
                    original.title != self.cleaned_data["title"],
                    original.start_at != self.cleaned_data["start_at"],
                    original.end_at != self.cleaned_data["end_at"],
                    original.location != self.cleaned_data["location"],
                ]
            ):
                self.instance.ical_sequence += 1
        else:
            self.instance.created_by = user

        mode = self.cleaned_data.get("signup_mode") or SignupMode.NONE
        self.instance.signup_mode = mode
        event = self.save()
        primary_reglist = event.reglists.order_by("pk").first()

        if mode == SignupMode.RSVP:
            comment_label = self.cleaned_data.get("signup_comment_label") or "Kommentar"
            deadline = self.cleaned_data.get("signup_deadline")
            admin_group = Group.objects.filter(slug="anmalningslisteadm").first()

            if primary_reglist is None:
                primary_reglist = Reglist.objects.create(
                    event=event,
                    name=f"Anmälan: {event.title}",
                    deadline=deadline,
                    comment_label=comment_label,
                    admin_group=admin_group,
                )
            else:
                primary_reglist.name = f"Anmälan: {event.title}"
                primary_reglist.deadline = deadline
                primary_reglist.comment_label = comment_label
                primary_reglist.save(
                    update_fields=["name", "deadline", "comment_label", "updated_at"]
                )

            selected_groups = list(self.cleaned_data.get("signup_target_groups") or [])
            selected_ids = {g.pk for g in selected_groups}
            primary_reglist.target_groups.exclude(group_id__in=selected_ids).delete()
            for group in selected_groups:
                ReglistTargetGroup.objects.update_or_create(
                    reglist=primary_reglist,
                    group=group,
                    defaults={"expected": True},
                )
            snapshot_reglist_invitees(primary_reglist, selected_groups)
        elif mode == SignupMode.SLOTS:
            self._sync_slots(event)
            if primary_reglist is not None and primary_reglist.registrations.count() == 0:
                primary_reglist.delete()
        elif primary_reglist is not None and primary_reglist.registrations.count() == 0:
            primary_reglist.delete()

        return event

    def _sync_slots(self, event: Event) -> None:
        """Create initial EventSlots for a slot-based Sjungning when none exist yet."""
        if event.slots.exists():
            return
        contract_group: Group | None = self.cleaned_data.get("slots_contract_group")
        if contract_group is not None:
            order = 10
            for member in resolve_group_members(contract_group):
                part = (
                    member.voice_part
                    if member.voice_part
                    in {
                        VoicePart.T1,
                        VoicePart.T2,
                        VoicePart.B1,
                        VoicePart.B2,
                        VoicePart.DIR,
                    }
                    else VoicePart.T1
                )
                EventSlot.objects.create(
                    event=event,
                    voice_part=part,
                    member=member,
                    expected_member=member,
                    sort_order=order,
                )
                order += 10
            return

        counts = [
            (VoicePart.T1, self.cleaned_data.get("slots_t1") or 0, 10),
            (VoicePart.T2, self.cleaned_data.get("slots_t2") or 0, 20),
            (VoicePart.B1, self.cleaned_data.get("slots_b1") or 0, 30),
            (VoicePart.B2, self.cleaned_data.get("slots_b2") or 0, 40),
            (VoicePart.DIR, self.cleaned_data.get("slots_dir") or 0, 50),
        ]
        for voice_part, count, base_order in counts:
            for idx in range(count):
                EventSlot.objects.create(
                    event=event,
                    voice_part=voice_part,
                    sort_order=base_order + idx,
                )


class RsvpForm(forms.Form):
    """RSVP submission form for a Reglist."""

    status = forms.ChoiceField(choices=RegistrationStatus.choices)
    comment = forms.CharField(required=False, max_length=500)


class EventSlotAddForm(forms.Form):
    """Quick form to add a single voice slot to an existing Event."""

    voice_part = forms.ChoiceField(
        choices=[
            (VoicePart.T1, "T1"),
            (VoicePart.T2, "T2"),
            (VoicePart.B1, "B1"),
            (VoicePart.B2, "B2"),
            (VoicePart.DIR, "Dirigent"),
        ],
        label="Stämma",
    )
    note = forms.CharField(required=False, max_length=200, label="Notering")

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", INPUT_CLASS)


class AnnouncementForm(forms.ModelForm):
    """Create or edit a Startsida bulletin-board announcement."""

    class Meta:
        model = Announcement
        fields = ("title", "body", "is_pinned")
        widgets = {
            "body": forms.Textarea(attrs={"rows": 5}),
        }

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs.setdefault("class", CHECKBOX_CLASS)
            else:
                field.widget.attrs.setdefault("class", INPUT_CLASS)
