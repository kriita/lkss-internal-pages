from __future__ import annotations

from typing import Any

import pytest
from django.core.management import CommandError, call_command

from groups.google_sync import (
    build_desired_google_groups,
    normalize_email_key,
    sync_all_google_groups,
)
from groups.models import Group, GroupKind, GroupMembership, Role, RoleAssignment
from members.models import MembershipStatus
from members.tests.factories import MemberFactory


class FakeDirectoryClient:
    """In-memory fake of GoogleDirectoryClient for deterministic sync tests."""

    def __init__(self, initial_groups: dict[str, dict[str, Any]] | None = None) -> None:
        self.groups: dict[str, dict[str, Any]] = initial_groups or {}
        self.added_calls: list[tuple[str, str]] = []
        self.removed_calls: list[tuple[str, str]] = []
        self.created_calls: list[str] = []
        self.alias_calls: list[tuple[str, str]] = []

    def get_group(self, group_email: str) -> dict[str, Any] | None:
        return self.groups.get(group_email)

    def create_group(self, email: str, name: str, description: str) -> dict[str, Any]:
        self.created_calls.append(email)
        self.groups[email] = {"email": email, "name": name, "aliases": [], "members": []}
        return self.groups[email]

    def ensure_alias(self, group_email: str, alias_email: str) -> bool:
        self.alias_calls.append((group_email, alias_email))
        self.groups[group_email].setdefault("aliases", []).append(alias_email)
        return True

    def list_members(self, group_email: str) -> list[str]:
        return list(self.groups[group_email].get("members", []))

    def add_member(self, group_email: str, member_email: str) -> bool:
        self.added_calls.append((group_email, member_email))
        self.groups[group_email].setdefault("members", []).append(member_email)
        return True

    def remove_member(self, group_email: str, member_email: str) -> bool:
        self.removed_calls.append((group_email, member_email))
        members = self.groups[group_email].get("members", [])
        if member_email in members:
            members.remove(member_email)
        return True


def test_normalize_email_key_gmail_dots():
    assert normalize_email_key("Kalle.Tenor@gmail.com") == "kalletenor@gmail.com"
    assert normalize_email_key("kalle.tenor@lkss.se") == "kalle.tenor@lkss.se"


@pytest.mark.django_db
def test_google_groups_sync_diff_dry_run_and_safety_brake():
    m1 = MemberFactory(email="Kalle.Tenor@gmail.com", membership_status=MembershipStatus.ACTIVE)
    m2 = MemberFactory(email="oskar.bas@lkss.test", membership_status=MembershipStatus.ACTIVE)
    styrelse = Group.objects.create(
        name="Styrelse",
        slug="styrelse",
        kind=GroupKind.MANUAL,
        email_address="styrelse@lkss.se",
        email_aliases="st@lkss.se",
    )
    GroupMembership.objects.create(group=styrelse, member=m1)
    GroupMembership.objects.create(group=styrelse, member=m2)

    role = Role.objects.create(
        name="Webbmästare",
        slug="webbmaster",
        email_address="webbmaster@lkss.se",
    )
    RoleAssignment.objects.create(role=role, member=m1)

    desired = build_desired_google_groups()
    assert [g.email for g in desired] == ["styrelse@lkss.se", "webbmaster@lkss.se"]

    # Google already has Gmail dot variant `kalletenor@gmail.com` -> should NOT be added/removed
    # Google also has 3 stale emails; max_removals=2 triggers safety brake!
    client = FakeDirectoryClient(
        initial_groups={
            "styrelse@lkss.se": {
                "email": "styrelse@lkss.se",
                "aliases": [],
                "members": [
                    "kalletenor@gmail.com",
                    "stale1@lkss.test",
                    "stale2@lkss.test",
                    "stale3@lkss.test",
                ],
            }
        }
    )

    # 1. Dry-run makes zero mutations
    dry_results = sync_all_google_groups(client, dry_run=True, max_removals=2)
    assert client.added_calls == []
    assert client.removed_calls == []
    st_res = next(r for r in dry_results if r.group_email == "styrelse@lkss.se")
    assert st_res.added == ["oskar.bas@lkss.test"]
    assert len(st_res.removed) == 3
    assert st_res.warnings  # safety brake triggered

    # 2. Live run without --force-removals adds m2, adds alias, but blocks >max_removals
    sync_all_google_groups(client, dry_run=False, max_removals=2)
    assert ("styrelse@lkss.se", "oskar.bas@lkss.test") in client.added_calls
    assert ("styrelse@lkss.se", "st@lkss.se") in client.alias_calls
    assert client.removed_calls == []

    # 3. With force_removals=True + create_missing=True, creates webbmaster@lkss.se & cleans stale
    sync_all_google_groups(
        client, dry_run=False, create_missing=True, max_removals=2, force_removals=True
    )
    assert "webbmaster@lkss.se" in client.created_calls
    assert len(client.removed_calls) == 3
    assert sorted(client.groups["styrelse@lkss.se"]["members"]) == [
        "kalletenor@gmail.com",
        "oskar.bas@lkss.test",
    ]


@pytest.mark.django_db
def test_sync_google_groups_command_requires_env(monkeypatch):
    monkeypatch.delenv("GOOGLE_WORKSPACE_ADMIN_EMAIL", raising=False)
    monkeypatch.delenv("GOOGLE_WORKSPACE_SERVICE_ACCOUNT_FILE", raising=False)
    monkeypatch.delenv("GOOGLE_WORKSPACE_SERVICE_ACCOUNT_JSON", raising=False)
    with pytest.raises(CommandError):
        call_command("sync_google_groups", "--dry-run")
