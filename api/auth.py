from __future__ import annotations

from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.forms import PasswordResetForm
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.http import HttpRequest
from django.middleware.csrf import get_token
from ninja import Router
from ninja.errors import HttpError

from api.schemas import (
    CurrentUserOut,
    LoginIn,
    MessageOut,
    PasswordChangeIn,
    PasswordResetIn,
    PermissionsOut,
)
from events.services import (
    can_manage_announcements,
    can_manage_events,
    pending_signups_for_member,
)
from gallery.services import can_manage_gallery
from groups.services import can_manage_positions
from members.models import Member
from members.views import can_manage_members

router = Router(tags=["auth"])


def serialize_current_user(user: Member) -> CurrentUserOut:
    return CurrentUserOut(
        id=user.pk,
        email=user.email,
        full_name=user.full_name,
        first_name=user.first_name,
        last_name=user.last_name,
        voice_part=user.voice_part,
        voice_part_display=user.get_voice_part_display() if user.voice_part else "",
        membership_status=user.membership_status,
        membership_status_display=user.get_membership_status_display(),
        photo_url=user.photo.url if user.photo else None,
        pending_count=len(pending_signups_for_member(user)),
        permissions=PermissionsOut(
            can_manage_events=can_manage_events(user),
            can_manage_announcements=can_manage_announcements(user),
            can_manage_positions=can_manage_positions(user),
            can_manage_members=can_manage_members(user),
            can_manage_gallery=can_manage_gallery(user),
            is_staff=user.is_staff,
            is_superuser=user.is_superuser,
        ),
    )


@router.get("/csrf", auth=None, response=MessageOut)
def get_csrf_token(request: HttpRequest) -> MessageOut:
    """Ensure the browser receives a CSRF cookie before state-changing requests."""
    get_token(request)
    return MessageOut(detail="CSRF cookie set.")


@router.post("/login", auth=None, response=CurrentUserOut)
def login_view(request: HttpRequest, payload: LoginIn) -> CurrentUserOut:
    """Authenticate by email + password using Django session cookies and django-axes."""
    email = payload.email.strip().lower()
    user = authenticate(request=request, email=email, password=payload.password)
    if user is None:
        raise HttpError(401, "Felaktig e-postadress eller lösenord.")
    if not user.is_active or getattr(user, "is_deceased", False):
        raise HttpError(403, "Kontot är inaktiverat.")

    login(request, user)
    get_token(request)
    return serialize_current_user(user)


@router.post("/logout", response=MessageOut)
def logout_view(request: HttpRequest) -> MessageOut:
    """End the current Django session."""
    logout(request)
    return MessageOut(detail="Utloggad.")


@router.get("/me", response=CurrentUserOut)
def me_view(request: HttpRequest) -> CurrentUserOut:
    """Return the currently logged-in member and permission flags."""
    return serialize_current_user(request.user)  # type: ignore[arg-type]


@router.post("/password-change", response=MessageOut)
def password_change_view(request: HttpRequest, payload: PasswordChangeIn) -> MessageOut:
    """Change password for the currently logged-in member."""
    user: Member = request.user  # type: ignore[assignment]
    if not user.check_password(payload.old_password):
        raise HttpError(400, "Nuvarande lösenord stämmer inte.")
    if payload.new_password1 != payload.new_password2:
        raise HttpError(400, "De nya lösenorden matchar inte.")
    try:
        validate_password(payload.new_password1, user=user)
    except ValidationError as exc:
        raise HttpError(400, " ".join(exc.messages)) from exc

    user.set_password(payload.new_password1)
    user.save(update_fields=["password"])
    update_session_auth_hash(request, user)
    return MessageOut(detail="Lösenordet har uppdaterats.")


@router.post("/password-reset", auth=None, response=MessageOut)
def password_reset_view(request: HttpRequest, payload: PasswordResetIn) -> MessageOut:
    """Trigger Django's password-reset email flow (never leaks whether email exists)."""
    form = PasswordResetForm(data={"email": payload.email.strip().lower()})
    if form.is_valid():
        form.save(request=request, use_https=request.is_secure())
    return MessageOut(
        detail="Om adressen finns i medlemsregistret har en återställningslänk skickats."
    )
