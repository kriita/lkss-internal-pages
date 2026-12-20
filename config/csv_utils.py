from __future__ import annotations

import csv
import io
import re
from collections.abc import Iterable
from typing import Any

from django.http import HttpResponse

_NUMERIC_PHONE_RE = re.compile(r"^[+-]?[\d\s()./-]+$")


def sanitize_csv_cell(value: Any) -> Any:
    """Neutralize spreadsheet formula-injection prefixes (CWE-1236) while keeping phone numbers."""
    if not isinstance(value, str):
        return value
    stripped = value.lstrip()
    if not stripped:
        return value
    first = stripped[0]
    if first in ("=", "@", "\t", "\r"):
        return f"'{value}"
    if first in ("+", "-") and not _NUMERIC_PHONE_RE.match(stripped):
        return f"'{value}"
    return value


def csv_download_response(
    filename: str,
    headers: list[str],
    rows: Iterable[list[Any]],
    *,
    escape_formulas: bool = True,
) -> HttpResponse:
    """Build a UTF-8 BOM CSV HttpResponse compatible with Excel and Google Workspace."""
    buffer = io.StringIO()
    buffer.write("\ufeff")
    writer = csv.writer(buffer)
    writer.writerow(headers)
    for row in rows:
        if escape_formulas:
            writer.writerow([sanitize_csv_cell(cell) for cell in row])
        else:
            writer.writerow(row)

    safe_filename = re.sub(r'["\r\n]+', "_", filename).strip() or "export.csv"
    response = HttpResponse(buffer.getvalue(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{safe_filename}"'
    return response
