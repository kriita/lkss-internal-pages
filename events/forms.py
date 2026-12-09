from __future__ import annotations

from django import forms
from django.core.exceptions import ValidationError

from events.models import (
    Event,
    EventVisibility,
    RegistrationStatus,
    Reglist,
    ReglistTargetGroup,
)
from groups.models import Group
from members.models import Member

INPUT_CLASS = (
    "mt-1 block w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm "
    "text-slate-900 shadow-xs focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 "
    "focus:outline-none"
)
CHECKBOX_CLASS = "h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
DATETIME_FORMATS = ["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"]


class EventWithSignupForm(forms.ModelForm):
    """Event creation/editing form with bundled optional Reglist signup toggle."""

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
        }

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        self.fields["start_at"].input_formats = DATETIME_FORMATS
        self.fields["end_at"].input_formats = DATETIME_FORMATS
        self.fields["audience_groups"].queryset = Group.objects.all().order_by("sort_order", "name")

        primary_reglist: Reglist | None = None
        if self.instance and self.instance.pk:
            primary_reglist = self.instance.reglists.order_by("pk").first()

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
        return cleaned

    def save_with_reglist(self, user: Member) -> Event:
        """Save the Event (bumping ical_sequence on schedule/location edits) and sync Reglist."""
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

        event = self.save()
        primary_reglist = event.reglists.order_by("pk").first()

        if self.cleaned_data.get("enable_signup"):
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
        elif primary_reglist is not None and primary_reglist.registrations.count() == 0:
            primary_reglist.delete()

        return event


class RsvpForm(forms.Form):
    """RSVP submission form for a Reglist."""

    status = forms.ChoiceField(choices=RegistrationStatus.choices)
    comment = forms.CharField(required=False, max_length=500)
