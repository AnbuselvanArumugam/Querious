"""Safe names for files, tables and columns."""

import re
from pathlib import PurePosixPath

import duckdb

_RESERVED = {
    row[0] for row in duckdb.connect(":memory:").execute(
        "SELECT keyword_name FROM duckdb_keywords() WHERE keyword_category <> 'unreserved'"
    ).fetchall()
}


def safe_filename(name: str | None) -> str:
    """The bare file name for display. It is never used to build a path."""
    base = PurePosixPath((name or "").replace("\\", "/")).name
    base = re.sub(r"[^\w .()\-]", "_", base).strip(" .")
    return base[-120:] or "upload"


def clean_identifier(value, fallback: str, reserved_suffix: str) -> str:
    """A lower-case name that never needs quoting in SQL."""
    name = re.sub(r"\W+", "_", str(value).strip()).strip("_").lower()
    name = re.sub(r"_+", "_", name)[:60].strip("_")
    if not name:
        return fallback
    if name[0].isdigit():
        name = f"{fallback.split('_')[0]}_{name}"
    return f"{name}_{reserved_suffix}" if name in _RESERVED else name


def unique_name(name: str, taken: set[str]) -> str:
    candidate, n = name, 2
    while candidate in taken:
        candidate, n = f"{name}_{n}", n + 1
    return candidate
