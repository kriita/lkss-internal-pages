from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError

from groups.google_sync import GoogleDirectoryClient, sync_all_google_groups


class Command(BaseCommand):
    help = "Sync LKSS Groups & Role mailing lists to Google Workspace Groups via Admin SDK."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Show planned additions/removals without modifying Google Workspace.",
        )
        parser.add_argument(
            "--group",
            default="",
            help="Optional group slug or email address to sync only one list.",
        )
        parser.add_argument(
            "--domain",
            default="lkss.se",
            help="Primary Google Workspace domain (default: lkss.se).",
        )
        parser.add_argument(
            "--create-missing-groups",
            action="store_true",
            help="Create missing Google Groups automatically when they do not yet exist.",
        )
        parser.add_argument(
            "--max-removals",
            type=int,
            default=15,
            help="Safety threshold for maximum member removals per group (default: 15).",
        )
        parser.add_argument(
            "--force-removals",
            action="store_true",
            help="Allow removals exceeding --max-removals.",
        )

    def handle(self, *args, **options) -> None:
        try:
            client = GoogleDirectoryClient()
        except ValueError as exc:
            raise CommandError(str(exc)) from exc

        dry_run: bool = options["dry_run"]
        results = sync_all_google_groups(
            client,
            domain=options["domain"],
            dry_run=dry_run,
            target_filter=options["group"],
            create_missing=options["create_missing_groups"],
            max_removals=options["max_removals"],
            force_removals=options["force_removals"],
        )

        prefix = "[DRY-RUN] " if dry_run else ""
        for res in results:
            if res.skipped_reason:
                self.stdout.write(f"{prefix}{res.group_email}: HOPPAD ({res.skipped_reason})")
                continue
            status_parts = [
                f"+{len(res.added)}",
                f"-{len(res.removed)}",
            ]
            if res.created_group:
                status_parts.append("NY GRUPP")
            if res.aliases_added:
                status_parts.append(f"alias:+{len(res.aliases_added)}")
            self.stdout.write(f"{prefix}{res.group_email}: {' '.join(status_parts)}")
            for warn in res.warnings:
                self.stderr.write(self.style.WARNING(f"  {warn}"))
