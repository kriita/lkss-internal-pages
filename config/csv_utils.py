from __future__ import annotations

import csv
import io
from collections.abc import Iterable
from typing import Any

from django.http import HttpResponse


def csv_download_response(
    filename: str,
    headers: list[str],
    rows: Iterable[list[Any]],
) -> HttpResponse:
    """Build a UTF-8 BOM CSV HttpResponse compatible with Excel and Google Workspace."""
    buffer = io.StringIO()
    buffer.write("\ufeff")
    writer = csv.writer(buffer)
    writer.writerow(headers)
    for row in rows:
        writer.writerow(row)

    response = HttpResponse(buffer.getvalue(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response
