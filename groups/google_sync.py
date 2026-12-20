from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, Protocol
from urllib.parse import quote

from google.auth.transport.requests import AuthorizedSession
from google.oauth2 import service_account

from groups.models import Group, Role, extract_local_part
from groups.services import GroupResolver

GOOGLE_DIRECTORY_SCOPES = (
    "https://www.googleapis.com/auth/admin.directory.group",
    "https://www.googleapis.com/auth/admin.directory.group.member",
)
ADMIN_DIRECTORY_BASE = "https://admin.googleapis.com/admin/directory/v1"


def normalize_email_key(email: str) -> str:
    """Normalize email for diffing (Gmail local-part dots are ignored, matching VVP)."""
    cleaned = email.strip().lower()
    if "@" not in cleaned:
        return cleaned
    local, domain = cleaned.split("@", 1)
    if domain in {"gmail.com", "googlemail.com"}:
        local = local.replace(".", "")
    return f"{local}@{domain}"


@dataclass(frozen=True, slots=True)
class DesiredGoogleGroup:
    email: str
    name: str
    description: str
    aliases: tuple[str, ...]
    members: tuple[str, ...]
    slug: str


@dataclass(slots=True)
class GroupSyncResult:
    group_email: str
    created_group: bool = False
    aliases_added: list[str] = field(default_factory=list)
    added: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    skipped_reason: str = ""
    warnings: list[str] = field(default_factory=list)


class DirectoryClientProtocol(Protocol):
    def get_group(self, group_email: str) -> dict[str, Any] | None: ...
    def create_group(self, email: str, name: str, description: str) -> dict[str, Any]: ...
    def ensure_alias(self, group_email: str, alias_email: str) -> bool: ...
    def list_members(self, group_email: str) -> list[str]: ...
    def add_member(self, group_email: str, member_email: str) -> bool: ...
    def remove_member(self, group_email: str, member_email: str) -> bool: ...


class GoogleDirectoryClient:
    """Thin Google Admin SDK Directory v1 client using Service Account Domain-Wide Delegation."""

    def __init__(
        self,
        *,
        admin_email: str | None = None,
        service_account_file: str | None = None,
        service_account_json: str | None = None,
    ) -> None:
        subject = (admin_email or os.environ.get("GOOGLE_WORKSPACE_ADMIN_EMAIL", "")).strip()
        sa_file = (
            service_account_file or os.environ.get("GOOGLE_WORKSPACE_SERVICE_ACCOUNT_FILE", "")
        ).strip()
        sa_json = (
            service_account_json or os.environ.get("GOOGLE_WORKSPACE_SERVICE_ACCOUNT_JSON", "")
        ).strip()

        if not subject:
            raise ValueError("GOOGLE_WORKSPACE_ADMIN_EMAIL måste anges.")
        if sa_json:
            info = json.loads(sa_json)
            creds = service_account.Credentials.from_service_account_info(
                info,
                scopes=GOOGLE_DIRECTORY_SCOPES,
                subject=subject,
            )
        elif sa_file:
            creds = service_account.Credentials.from_service_account_file(
                sa_file,
                scopes=GOOGLE_DIRECTORY_SCOPES,
                subject=subject,
            )
        else:
            raise ValueError(
                "Ange GOOGLE_WORKSPACE_SERVICE_ACCOUNT_FILE eller "
                "GOOGLE_WORKSPACE_SERVICE_ACCOUNT_JSON."
            )

        self.session = AuthorizedSession(creds)

    def get_group(self, group_email: str) -> dict[str, Any] | None:
        resp = self.session.get(f"{ADMIN_DIRECTORY_BASE}/groups/{quote(group_email)}")
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        return resp.json()

    def create_group(self, email: str, name: str, description: str) -> dict[str, Any]:
        resp = self.session.post(
            f"{ADMIN_DIRECTORY_BASE}/groups",
            json={"email": email, "name": name, "description": description[:4096]},
        )
        resp.raise_for_status()
        return resp.json()

    def ensure_alias(self, group_email: str, alias_email: str) -> bool:
        resp = self.session.post(
            f"{ADMIN_DIRECTORY_BASE}/groups/{quote(group_email)}/aliases",
            json={"alias": alias_email},
        )
        if resp.status_code == 409:
            return False
        resp.raise_for_status()
        return True

    def list_members(self, group_email: str) -> list[str]:
        emails: list[str] = []
        page_token: str | None = None
        while True:
            params: dict[str, str | int] = {"maxResults": 200}
            if page_token:
                params["pageToken"] = page_token
            resp = self.session.get(
                f"{ADMIN_DIRECTORY_BASE}/groups/{quote(group_email)}/members",
                params=params,
            )
            resp.raise_for_status()
            data = resp.json()
            for item in data.get("members", []):
                # Only manage individual USER members; leave nested GROUP/OWNER entries untouched
                if item.get("type", "USER") == "USER" and item.get("role", "MEMBER") == "MEMBER":
                    addr = str(item.get("email", "")).strip()
                    if addr:
                        emails.append(addr)
            page_token = data.get("nextPageToken")
            if not page_token:
                break
        return emails

    def add_member(self, group_email: str, member_email: str) -> bool:
        resp = self.session.post(
            f"{ADMIN_DIRECTORY_BASE}/groups/{quote(group_email)}/members",
            json={"email": member_email, "role": "MEMBER"},
        )
        if resp.status_code == 409:
            return False
        resp.raise_for_status()
        return True

    def remove_member(self, group_email: str, member_email: str) -> bool:
        resp = self.session.delete(
            f"{ADMIN_DIRECTORY_BASE}/groups/{quote(group_email)}/members/{quote(member_email)}"
        )
        if resp.status_code == 404:
            return False
        resp.raise_for_status()
        return True


def _canonical_domain_email(raw: str, domain: str) -> str:
    cleaned = raw.strip().lower()
    if "@" not in cleaned:
        return f"{cleaned}@{domain.lower()}"
    return cleaned


def build_desired_google_groups(
    domain: str = "lkss.se",
    resolver: GroupResolver | None = None,
) -> list[DesiredGoogleGroup]:
    """Build desired primary Google Groups and their recipients from Groups and Roles."""
    active_resolver = resolver or GroupResolver()
    desired_by_email: dict[str, DesiredGoogleGroup] = {}

    for group in Group.objects.exclude(email_address="").order_by("sort_order", "name"):
        primary = _canonical_domain_email(group.email_address, domain)
        aliases = tuple(
            _canonical_domain_email(a, domain)
            for a in group.alias_list
            if a and _canonical_domain_email(a, domain) != primary
        )
        recipients = tuple(active_resolver.mailing_list_recipients(primary))
        desired_by_email[primary] = DesiredGoogleGroup(
            email=primary,
            name=group.name,
            description=group.description,
            aliases=aliases,
            members=recipients,
            slug=group.slug,
        )

    for role in Role.objects.exclude(email_address="").order_by("sort_order", "name"):
        primary = _canonical_domain_email(role.email_address, domain)
        recipients = tuple(active_resolver.mailing_list_recipients(primary))
        if primary in desired_by_email:
            existing = desired_by_email[primary]
            merged = tuple(sorted(set(existing.members) | set(recipients)))
            desired_by_email[primary] = DesiredGoogleGroup(
                email=existing.email,
                name=existing.name,
                description=existing.description,
                aliases=existing.aliases,
                members=merged,
                slug=existing.slug,
            )
        else:
            desired_by_email[primary] = DesiredGoogleGroup(
                email=primary,
                name=role.name,
                description=role.description,
                aliases=(),
                members=recipients,
                slug=role.slug,
            )

    return sorted(desired_by_email.values(), key=lambda g: g.email)


def sync_all_google_groups(
    client: DirectoryClientProtocol,
    *,
    domain: str = "lkss.se",
    dry_run: bool = True,
    target_filter: str = "",
    create_missing: bool = False,
    max_removals: int = 15,
    force_removals: bool = False,
) -> list[GroupSyncResult]:
    """Diff and synchronize desired LKSS mailing lists against Google Workspace Groups."""
    desired_groups = build_desired_google_groups(domain=domain)
    norm_filter = extract_local_part(target_filter) if target_filter else ""
    results: list[GroupSyncResult] = []

    for desired in desired_groups:
        if (
            norm_filter
            and desired.slug != target_filter.strip()
            and (extract_local_part(desired.email) != norm_filter)
        ):
            continue

        res = GroupSyncResult(group_email=desired.email)
        remote = client.get_group(desired.email)
        if remote is None:
            if not create_missing:
                res.skipped_reason = (
                    "Gruppen saknas i Google Workspace (använd --create-missing-groups)."
                )
                results.append(res)
                continue
            res.created_group = True
            if not dry_run:
                client.create_group(desired.email, desired.name, desired.description)
            current_raw: list[str] = []
        else:
            current_raw = client.list_members(desired.email)

        existing_aliases = {a.lower() for a in remote.get("aliases", [])} if remote else set()
        for alias in desired.aliases:
            if alias.lower() not in existing_aliases:
                res.aliases_added.append(alias)
                if not dry_run:
                    client.ensure_alias(desired.email, alias)

        desired_by_key = {normalize_email_key(e): e for e in desired.members}
        current_by_key = {normalize_email_key(e): e for e in current_raw}

        to_add = [raw for key, raw in desired_by_key.items() if key not in current_by_key]
        to_remove = [raw for key, raw in current_by_key.items() if key not in desired_by_key]

        res.added = sorted(to_add)
        res.removed = sorted(to_remove)

        if len(to_remove) > max_removals and not force_removals:
            res.warnings.append(
                f"Säkerhetsspärr: {len(to_remove)} borttagningar överskrider max {max_removals} "
                "(kör med --force-removals för att tillämpa borttagningar)."
            )
            if not dry_run:
                for email in res.added:
                    client.add_member(desired.email, email)
            results.append(res)
            continue

        if not dry_run:
            for email in res.added:
                client.add_member(desired.email, email)
            for email in res.removed:
                client.remove_member(desired.email, email)

        results.append(res)

    return results
