from __future__ import annotations

from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from migration.importer import import_legacy_data
from migration.legacy_parser import parse_mysql_dump


class Command(BaseCommand):
    help = "Idempotently import members, groups, events, and reglists from a legacyweb MySQL dump."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("dump_path", type=str, help="Path to .sql or .sql.gz mysqldump file.")
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Parse and validate inside a rolled-back transaction without saving changes.",
        )
        parser.add_argument(
            "--encoding",
            default="utf-8",
            help="Character encoding of the SQL dump (default: utf-8).",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        path = Path(options["dump_path"])
        if not path.is_file():
            raise CommandError(f"Filen hittades inte: {path}")

        tables = parse_mysql_dump(path, encoding=options["encoding"])

        with transaction.atomic():
            report = import_legacy_data(tables)
            if options["dry_run"]:
                transaction.set_rollback(True)

        prefix = "[DRY-RUN] " if options["dry_run"] else ""
        self.stdout.write(
            self.style.SUCCESS(
                f"{prefix}Migrering klar: "
                f"medlemmar +{report.members_created}/~{report.members_updated}, "
                f"roller +{report.roles_created}/~{report.roles_updated}, "
                f"grupper +{report.groups_created}/~{report.groups_updated} "
                f"(hoppade över {report.groups_skipped}), "
                f"händelser +{report.events_created}/~{report.events_updated} "
                f"(hoppade över {report.events_skipped}), "
                f"anmälningslistor +{report.reglists_created}/~{report.reglists_updated}, "
                f"anmälningar {report.registrations_synced}."
            )
        )
        for warning in report.warnings:
            self.stdout.write(self.style.WARNING(f"  VARNING: {warning}"))
