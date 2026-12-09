from __future__ import annotations

from django import forms
from django.core.exceptions import ValidationError

from groups.models import Group, GroupKind, GroupMembership
from members.models import Member

MAX_PHOTO_BYTES = 5 * 1024 * 1024  # 5 MB

TEXT_INPUT_CLASS = "lkss-input"
CHECKBOX_CLASS = (
    "h-4 w-4 rounded border-[#d6cebc] text-[#132238] focus:ring-[#132238] "
    "dark:border-[#334055] dark:text-[#d4aa48] dark:focus:ring-[#e3bf66]"
)
FILE_INPUT_CLASS = (
    "mt-1 block w-full text-sm text-[#575e6a] file:mr-3 file:rounded-lg file:border-0 "
    "file:bg-[#f0ece1] file:px-3 file:py-2 file:text-sm file:font-medium "
    "file:text-[#132238] hover:file:bg-[#e2dccd] dark:text-[#9aa3b2] "
    "dark:file:bg-[#1e2533] dark:file:text-[#e3bf66]"
)


class MemberSelfEditForm(forms.ModelForm):
    """Self-service profile edit form for members (excludes privileged fields)."""

    class Meta:
        model = Member
        fields = (
            "first_name",
            "last_name",
            "nickname",
            "title",
            "photo",
            "phone_mobile",
            "phone_home",
            "phone_work",
            "address_line1",
            "address_line2",
            "postal_address",
            "country",
            "company",
            "website",
            "wont_eat",
            "notable_skills",
            "bio",
            "contact_method",
            "receives_fracktuellt",
            "personal_number",
        )
        widgets = {
            "notable_skills": forms.Textarea(attrs={"rows": 3}),
            "bio": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, forms.CheckboxInput):
                widget.attrs.setdefault("class", CHECKBOX_CLASS)
            elif isinstance(widget, forms.ClearableFileInput):
                widget.attrs.setdefault("class", FILE_INPUT_CLASS)
            else:
                widget.attrs.setdefault("class", TEXT_INPUT_CLASS)

    def clean_photo(self) -> object:
        photo = self.cleaned_data.get("photo")
        if photo and hasattr(photo, "size") and photo.size > MAX_PHOTO_BYTES:
            raise ValidationError("Bilden får vara högst 5 MB.")
        return photo


class MemberAdminForm(forms.ModelForm):
    """Inline administrative form for Matrikeladministratörer / staff."""

    member_groups = forms.ModelMultipleChoiceField(
        queryset=Group.objects.filter(
            kind__in=[GroupKind.MANUAL, GroupKind.TOUR, GroupKind.CONTRACT_CHOIR]
        ).order_by("sort_order", "name"),
        required=False,
        label="Grupper (manuella, resor & avtalskör)",
        widget=forms.SelectMultiple(attrs={"size": 6}),
    )

    class Meta:
        model = Member
        fields = (
            "first_name",
            "last_name",
            "nickname",
            "email",
            "voice_part",
            "membership_status",
            "start_term",
            "binder_number",
            "member_date",
            "deceased_date",
            "musicum_card_type",
            "musicum_card_number",
            "receives_fracktuellt",
            "is_active",
        )
        widgets = {
            "member_date": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
            "deceased_date": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
        }

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        self.fields["member_groups"].queryset = Group.objects.filter(
            kind__in=[GroupKind.MANUAL, GroupKind.TOUR, GroupKind.CONTRACT_CHOIR]
        ).order_by("sort_order", "name")
        if self.instance and self.instance.pk:
            self.fields["member_groups"].initial = list(
                GroupMembership.objects.filter(
                    member=self.instance,
                    group__kind__in=[
                        GroupKind.MANUAL,
                        GroupKind.TOUR,
                        GroupKind.CONTRACT_CHOIR,
                    ],
                ).values_list("group_id", flat=True)
            )
        for field in self.fields.values():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs.setdefault("class", CHECKBOX_CLASS)
            else:
                field.widget.attrs.setdefault("class", TEXT_INPUT_CLASS)

    def clean_email(self) -> str | None:
        email = self.cleaned_data.get("email")
        if email is not None:
            cleaned = email.strip().lower()
            return cleaned or None
        return None

    def save(self, commit: bool = True) -> Member:
        is_new = self.instance.pk is None
        member = super().save(commit=False)
        if is_new and not member.password:
            member.set_unusable_password()
        if commit:
            member.save()
            selected_groups = list(self.cleaned_data.get("member_groups") or [])
            selected_ids = {g.pk for g in selected_groups}
            GroupMembership.objects.filter(
                member=member,
                group__kind__in=[
                    GroupKind.MANUAL,
                    GroupKind.TOUR,
                    GroupKind.CONTRACT_CHOIR,
                ],
            ).exclude(group_id__in=selected_ids).delete()
            for group in selected_groups:
                GroupMembership.objects.get_or_create(group=group, member=member)
        return member
