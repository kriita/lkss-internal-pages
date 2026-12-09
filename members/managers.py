from __future__ import annotations

from typing import TYPE_CHECKING, Any

from django.contrib.auth.base_user import BaseUserManager

if TYPE_CHECKING:
    from members.models import Member


def normalize_member_email(email: str | None) -> str | None:
    """Normalize email to lowercase, returning None for blank/empty values."""
    if not email:
        return None
    cleaned = email.strip().lower()
    return cleaned or None


class MemberManager(BaseUserManager["Member"]):
    """Custom user manager using nullable unique email as the login identifier."""

    use_in_migrations = True

    def _create_user(
        self,
        email: str | None,
        password: str | None = None,
        **extra_fields: Any,
    ) -> Member:
        normalized_email = normalize_member_email(email)
        user = self.model(email=normalized_email, **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_user(
        self,
        email: str | None = None,
        password: str | None = None,
        **extra_fields: Any,
    ) -> Member:
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(
        self,
        email: str,
        password: str | None = None,
        **extra_fields: Any,
    ) -> Member:
        normalized_email = normalize_member_email(email)
        if not normalized_email:
            raise ValueError("En superanvändare måste ha en e-postadress.")
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")

        return self._create_user(normalized_email, password, **extra_fields)
