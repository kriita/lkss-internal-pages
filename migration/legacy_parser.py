from __future__ import annotations

import gzip
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

STOCKHOLM_TZ = ZoneInfo("Europe/Stockholm")

LEGACY_TABLE_COLUMNS: dict[str, tuple[str, ...]] = {
    "additional_info": ("additional_info_id", "type", "description", "creator", "event_id"),
    "can_view": ("event_id", "group_id"),
    "derived_group_definition": ("group_id", "number", "operation", "operand_group_id"),
    "event": (
        "event_id",
        "title",
        "description",
        "start_date",
        "end_date",
        "place",
        "frontpage",
        "creator",
        "event_type",
        "visibility",
        "orphan",
        "timeless",
        "sequence_nr",
    ),
    "event_type": ("event_type_id", "name"),
    "group_member": ("group_id", "user_id"),
    "groups": ("group_id", "name", "email_address", "type", "comment", "derived"),
    "reglist": (
        "reglist_id",
        "name",
        "last_reg_date",
        "event_id",
        "description",
        "infoheader",
        "admin_group",
        "last_emailed_date",
    ),
    "reglist_participant": ("group_id", "reglist_id", "expected"),
    "reglist_registration": ("reglist_id", "user_id", "state", "info", "timestamp"),
    "user": (
        "user_id",
        "username",
        "password",
        "calendar_token",
        "firstname",
        "lastname",
        "nickname",
        "title",
        "address_1",
        "address_2",
        "address_3",
        "postal_address",
        "country",
        "phone_home",
        "phone_work",
        "phone_cellular",
        "phone_fax",
        "phone_summer",
        "start_term",
        "member_date",
        "quit_date",
        "part",
        "binder_number",
        "personal_number",
        "email_address",
        "im_address",
        "contact_method",
        "url",
        "photograph_url",
        "company",
        "deceased_date",
        "miscellaneous",
        "wont_eat",
        "notable_skills",
    ),
}

_INSERT_RE = re.compile(
    r"^\s*INSERT\s+(?:IGNORE\s+)?INTO\s+`?(?P<table>[a-zA-Z0-9_]+)`?\s*"
    r"(?:\((?P<cols>[^)]+)\)\s*)?VALUES\s*(?P<values>.+?)\s*;\s*$",
    re.DOTALL | re.IGNORECASE,
)

_MYSQL_UNESCAPE = {
    "0": "\0",
    "b": "\b",
    "n": "\n",
    "r": "\r",
    "t": "\t",
    "Z": "\x1a",
    "'": "'",
    '"': '"',
    "\\": "\\",
}


def _iter_sql_statements(stream: Any) -> list[str]:
    """Read SQL text from a file-like stream and extract INSERT statements."""
    statements: list[str] = []
    buf: list[str] = []
    in_string = False
    escape_next = False
    collecting = False

    for line in stream:
        if not collecting:
            stripped = line.lstrip()
            if not stripped or stripped.startswith(("--", "/*", "#")):
                continue
            if not stripped.upper().startswith("INSERT"):
                continue
            collecting = True

        buf.append(line)
        for ch in line:
            if escape_next:
                escape_next = False
                continue
            if ch == "\\" and in_string:
                escape_next = True
                continue
            if ch == "'":
                in_string = not in_string
                continue
            if ch == ";" and not in_string:
                statements.append("".join(buf))
                buf.clear()
                collecting = False
                break

    if buf and collecting:
        statements.append("".join(buf))
    return statements


def _parse_values_tuples(values_sql: str) -> list[list[Any]]:
    """Parse MySQL VALUES (...), (...) into Python lists."""
    rows: list[list[Any]] = []
    i = 0
    n = len(values_sql)

    while i < n:
        while i < n and values_sql[i] != "(":
            i += 1
        if i >= n:
            break
        i += 1  # skip '('

        row: list[Any] = []
        while i < n:
            while i < n and values_sql[i].isspace():
                i += 1
            if i >= n:
                break
            if values_sql[i] == ")":
                i += 1
                break

            if values_sql[i] == "'":
                i += 1
                chars: list[str] = []
                while i < n:
                    ch = values_sql[i]
                    if ch == "\\":
                        i += 1
                        if i < n:
                            esc = values_sql[i]
                            chars.append(_MYSQL_UNESCAPE.get(esc, esc))
                            i += 1
                        continue
                    if ch == "'":
                        if i + 1 < n and values_sql[i + 1] == "'":
                            chars.append("'")
                            i += 2
                            continue
                        i += 1
                        break
                    chars.append(ch)
                    i += 1
                row.append("".join(chars))
            else:
                start = i
                while i < n and values_sql[i] not in ",)":
                    i += 1
                token = values_sql[start:i].strip()
                if token.upper() == "NULL" or token == "":
                    row.append(None)
                else:
                    try:
                        row.append(int(token))
                    except ValueError:
                        try:
                            row.append(float(token))
                        except ValueError:
                            row.append(token)

            while i < n and values_sql[i].isspace():
                i += 1
            if i < n and values_sql[i] == ",":
                i += 1
            elif i < n and values_sql[i] == ")":
                i += 1
                break

        rows.append(row)
    return rows


def parse_mysql_dump(path: Path, encoding: str = "utf-8") -> dict[str, list[dict[str, Any]]]:
    """Parse a mysqldump .sql or .sql.gz file into {table_name: [row_dict, ...]}."""
    tables: dict[str, list[dict[str, Any]]] = {name: [] for name in LEGACY_TABLE_COLUMNS}

    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding=encoding, errors="replace") as stream:
        for stmt in _iter_sql_statements(stream):
            match = _INSERT_RE.match(stmt)
            if not match:
                continue
            table = match.group("table")
            if table not in LEGACY_TABLE_COLUMNS:
                continue

            cols_group = match.group("cols")
            if cols_group:
                columns = tuple(c.strip().strip("`") for c in cols_group.split(","))
            else:
                columns = LEGACY_TABLE_COLUMNS[table]

            for raw_row in _parse_values_tuples(match.group("values")):
                if len(raw_row) != len(columns):
                    continue
                tables[table].append(dict(zip(columns, raw_row, strict=True)))

    return tables


def parse_legacy_date(val: Any) -> date | None:
    """Parse a legacy MySQL date value, returning None for 0000-00-00 or empty."""
    if not val:
        return None
    if isinstance(val, date) and not isinstance(val, datetime):
        return val
    text = str(val).strip()
    if not text or text.startswith("0000-00-00"):
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def parse_legacy_datetime(val: Any) -> datetime | None:
    """Parse a legacy MySQL datetime value into Europe/Stockholm aware datetime."""
    if not val:
        return None
    if isinstance(val, datetime):
        return val if val.tzinfo else val.replace(tzinfo=STOCKHOLM_TZ)
    text = str(val).strip()
    if not text or text.startswith("0000-00-00"):
        return None
    try:
        dt = datetime.fromisoformat(text.replace(" ", "T"))
        return dt if dt.tzinfo else dt.replace(tzinfo=STOCKHOLM_TZ)
    except ValueError:
        return None
