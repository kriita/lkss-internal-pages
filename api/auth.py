from __future__ import annotations

from allauth.account.forms import ResetPasswordForm
from django.conf import settings
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.password_validation import validate_password
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.http import HttpRequest
from django.middleware.csrf import get_token
from ninja import Router
from ninja.errors import HttpError
from ninja.utils import check_csrf

from api.schemas import (
    CurrentUserOut,
    DemoAccountOut,
    DemoConfigOut,
    LoginIn,
    MessageOut,
    PasswordChangeIn,
    PasswordResetIn,
    PermissionsOut,
)
from config.security import axes_client_ip
from events.services import (
    can_manage_announcements,
    can_manage_events,
    pending_signups_for_member,
)
from gallery.services import can_manage_gallery
from groups.services import GroupResolver, can_manage_positions
from members.models import Member
from members.views import can_manage_members

router = Router(tags=["auth"])


def serialize_current_user(user: Member, resolver: GroupResolver | None = None) -> CurrentUserOut:
    active_resolver = resolver or GroupResolver()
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
        pending_count=len(pending_signups_for_member(user, resolver=active_resolver)),
        permissions=PermissionsOut(
            can_manage_events=can_manage_events(user, resolver=active_resolver),
            can_manage_announcements=can_manage_announcements(user, resolver=active_resolver),
            can_manage_positions=can_manage_positions(user, resolver=active_resolver),
            can_manage_members=can_manage_members(user, resolver=active_resolver),
            can_manage_gallery=can_manage_gallery(user, resolver=active_resolver),
            is_staff=user.is_staff,
            is_superuser=user.is_superuser,
        ),
    )


def _enforce_csrf(request: HttpRequest) -> None:
    """Enforce Django CSRF on anonymous state-changing endpoints (`auth=None`)."""
    if getattr(request, "_dont_enforce_csrf_checks", False):
        return
    csrf_error = check_csrf(request)
    if csrf_error:
        raise HttpError(403, "CSRF-kontroll misslyckades. Ladda om sidan och försök igen.")


@router.get("/demo", auth=None, response=DemoConfigOut)
def demo_config_view(request: HttpRequest) -> DemoConfigOut:
    """Return optional DEMO_MODE banner and test-account hints for VPS feedback."""
    if not settings.DEMO_MODE:
        return DemoConfigOut(enabled=False)
    return DemoConfigOut(
        enabled=True,
        banner_text=settings.DEMO_BANNER_TEXT,
        password_hint=settings.DEMO_LOGIN_PASSWORD,
        accounts=[
            DemoAccountOut(
                email="webbmaster@lkss.test",
                label="Webbmästare (Admin)",
                role_summary="Full redigering, /admin/ och CSV-export",
            ),
            DemoAccountOut(
                email="sangare@lkss.test",
                label="Aktiv sångare (T1)",
                role_summary="Obesvarade anmälningar och T1-stämplatser",
            ),
            DemoAccountOut(
                email="gamling@lkss.test",
                label="Gamling / Alumn (B1)",
                role_summary="Alumnivy, historiska poster och turnéer",
            ),
        ],
    )


@router.get("/csrf", auth=None, response=MessageOut)
def get_csrf_token(request: HttpRequest) -> MessageOut:
    """Ensure the browser receives a CSRF cookie before state-changing requests."""
    get_token(request)
    return MessageOut(detail="CSRF cookie set.")


@router.post("/login", auth=None, response=CurrentUserOut)
def login_view(request: HttpRequest, payload: LoginIn) -> CurrentUserOut:
    """Authenticate by email + password using Django session cookies and django-axes."""
    _enforce_csrf(request)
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
    """Trigger allauth's password-reset email flow (supports unusable-password onboarding)."""
    _enforce_csrf(request)
    client_ip = axes_client_ip(request)
    cache_key = f"pw_reset_rl:{client_ip}"
    attempts = cache.get(cache_key, 0)
    if attempts >= 5:
        raise HttpError(429, "För många återställningsförsök. Vänta några minuter.")
    cache.set(cache_key, attempts + 1, timeout=600)

    form = ResetPasswordForm(data={"email": payload.email.strip().lower()})
    if form.is_valid():
        form.save(request)
    return MessageOut(
        detail="Om adressen finns i medlemsregistret har en återställningslänk skickats."
    )
