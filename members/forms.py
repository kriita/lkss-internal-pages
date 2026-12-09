from __future__ import annotations

from django import forms
from django.core.exceptions import ValidationError

from members.models import Member

MAX_PHOTO_BYTES = 5 * 1024 * 1024  # 5 MB

TEXT_INPUT_CLASS = (
    "mt-1 block w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm "
    "text-slate-900 shadow-xs focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 "
    "focus:outline-none"
)
CHECKBOX_CLASS = "h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
FILE_INPUT_CLASS = (
    "mt-1 block w-full text-sm text-slate-600 file:mr-3 file:rounded-md file:border-0 "
    "file:bg-indigo-50 file:px-3 file:py-2 file:text-sm file:font-medium "
    "file:text-indigo-700 hover:file:bg-indigo-100"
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
