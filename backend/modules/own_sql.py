"""Recognises SQL that someone typed into the chat instead of a question.

Plain English can look like SQL: "Select customers from London". So there are
two levels. Clear SQL is always run as SQL, and its errors are shown. Text that
only might be SQL is tried, and becomes a normal question if it does not run.
"""

import re
from dataclasses import dataclass

from sqlglot import exp
from sqlglot.errors import SqlglotError

from modules.validator import _parse, extract_referenced_tables

_CHANGE = r"insert\s+into|update\s+\S+\s+set|delete\s+from|alter\s+table"
_START = re.compile(rf"(?:select|with|{_CHANGE}|(?:drop|create|truncate)\s+table)\b", re.I)
_IS_CHANGE = re.compile(rf"(?:{_CHANGE})\b", re.I)
# A second keyword that has to follow for the text to be SQL without any doubt.
_COMPLETE = re.compile(
    rf"select\b.*\bfrom\b|with\s+(?:recursive\s+)?\S+\s*(?:\([^)]*\)\s*)?as\s*\(|{_CHANGE}"
    r"|(?:drop|create|truncate)\s+table", re.I | re.S)
_SYMBOLS = re.compile(r"[*=<>;(]|\b(?:group|order)\s+by\b|\blimit\s+\d", re.I)
_ENGLISH = re.compile(r"\b(?:the|me|my|please|whose|which|that)\b|\?\s*$", re.I)
_QUOTED = re.compile(r"'(?:[^']|'')*'|\"[^\"]*\"")
_COMMENTS = re.compile(r"\A(?:\s*(?:--[^\n]*(?:\n|\Z)|/\*.*?\*/))+", re.S)
_FENCE = re.compile(r"\A```(?:sql)?\s*\n(.*?)\n?```\Z", re.I | re.S)


@dataclass(frozen=True)
class OwnSql:
    sql: str
    is_change: bool
    is_certain: bool


def find(message: str, active_tables) -> OwnSql | None:
    """The SQL in a message, or None if it is a question."""
    sql = message.strip()
    if fenced := _FENCE.match(sql):  # copied from another chat or a document
        sql = fenced[1].strip()
    start = _COMMENTS.sub("", sql).strip()
    if not _START.match(start):
        return None
    # Words inside quotes are data, so they say nothing about the language.
    bare = _QUOTED.sub("''", start)
    certain = bool(_COMPLETE.match(bare) and _SYMBOLS.search(bare) and not _ENGLISH.search(bare))
    if certain or _could_run(sql, {t.lower() for t in active_tables}):
        return OwnSql(sql, bool(_IS_CHANGE.match(start)) or _changes_data(sql), certain)
    return None


def _could_run(sql: str, active: set[str]) -> bool:
    try:
        trees = _parse(sql)
    except (SqlglotError, RecursionError):
        return False
    tables = {name.lower() for name in extract_referenced_tables(sql)}
    if tables:
        return tables <= active
    return bool(trees) and not any(tree.find(exp.Column) for tree in trees)  # SELECT 1 + 1


def _changes_data(sql: str) -> bool:
    """For a change that starts with WITH."""
    try:
        return isinstance(_parse(sql)[0], (exp.Insert, exp.Update, exp.Delete))
    except (SqlglotError, RecursionError, IndexError):
        return False
