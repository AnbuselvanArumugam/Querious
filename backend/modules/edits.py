"""Data changes: preview, apply and undo.

- preview() runs the change inside a transaction, records what it did and
  rolls it back.
- apply() saves a full copy of the table first, so undo() can put the exact
  previous version back. Uploaded files on disk are never touched.
"""

import json
import secrets
import threading
from contextlib import contextmanager

import duckdb

from modules import times
from modules.errors import AppError
from modules.validator import validate_edit

SAMPLE_ROWS = 20
MAX_VERSIONS_PER_TABLE = 20

METADATA = """
CREATE SEQUENCE IF NOT EXISTS _querious.edit_order;
CREATE TABLE IF NOT EXISTS _querious.edits (
    id VARCHAR PRIMARY KEY, table_name VARCHAR, sql VARCHAR, summary VARCHAR,
    preview VARCHAR, state VARCHAR, base_version INTEGER, position BIGINT, applied_at TIMESTAMP);
ALTER TABLE _querious.dataset_tables ADD COLUMN IF NOT EXISTS version INTEGER DEFAULT 0;
"""


def _quote(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _snapshot(edit_id: str) -> str:
    return f'_querious."before_{edit_id}"'


@contextmanager
def _limits(cursor, settings):
    """Stop a slow change, and turn database errors into clear ones."""
    timer = threading.Timer(settings.query_timeout_seconds, cursor.interrupt)
    timer.daemon = True
    timer.start()
    try:
        yield
    except duckdb.InterruptException:
        raise AppError("query_timeout", "The change took too long and was stopped.",
                       "Change fewer rows at a time.", 408) from None
    except duckdb.OutOfMemoryException:
        raise AppError("query_too_large", "The change needed more memory than this session has.",
                       "Change fewer rows at a time.", 422) from None
    except duckdb.Error as error:
        raise AppError("sql_failed", f"The change could not run. {error}",
                       "Correct the part named in the message and try again.", 422) from None
    finally:
        timer.cancel()


def _columns(cursor, table: str) -> list[tuple[str, str]]:
    return [(c[0], str(c[1])) for c in
            cursor.execute(f"SELECT * FROM {table} LIMIT 0").description]


def _version(cursor, table: str) -> int:
    row = cursor.execute("SELECT coalesce(version, 0) FROM _querious.dataset_tables "
                         "WHERE table_name = ?", [table]).fetchone()
    if row is None:
        raise AppError("dataset_not_found", f"The table {table} is no longer in this session.",
                       "Refresh the page and try again.", 404)
    return row[0]


def preview(session, sql: str, to_json) -> dict:
    table, message = validate_edit(sql, session.active_tables())
    if table is None:
        raise AppError("sql_rejected", message,
                       "Describe one change to one table, then try again.", 422)
    name = f"main.{_quote(table)}"

    with session._write_lock, session._db.cursor() as cursor:
        version = _version(cursor, table)
        cursor.execute("BEGIN TRANSACTION")
        try:
            with _limits(cursor, session.settings):
                before = _columns(cursor, name)
                cursor.execute(f"CREATE TEMP TABLE _before AS SELECT rowid AS _rid, * FROM {name}")
                cursor.execute(sql)
                after = _columns(cursor, name)
                _check_size(cursor, name, after, session.settings)
                details = _compare(cursor, name, before, after, to_json)
        finally:
            cursor.execute("ROLLBACK")

    edit_id = f"ed_{secrets.token_hex(6)}"
    result = {"edit_id": edit_id, "table": table, "sql": sql, "summary": "Change the data",
              **details}
    with session._write() as cursor:
        cursor.execute("INSERT INTO _querious.edits VALUES (?, ?, ?, ?, ?, 'proposed', ?, "
                       "NULL, NULL)", [edit_id, table, sql, result["summary"],
                                       json.dumps(result), version])
    return {**result, "state": "proposed"}


def _check_size(cursor, name: str, columns, settings):
    """A change must stay within the limits that uploads have."""
    if len(columns) > settings.max_columns:
        raise AppError("too_many_columns", "That would give the table too many columns.",
                       f"A table can have {settings.max_columns} columns.", 413)
    texts = [f"coalesce(sum(strlen({_quote(c)})), 0)" for c, kind in columns if kind == "VARCHAR"]
    rows, size = cursor.execute(
        f"SELECT count(*), {' + '.join(texts) or '0'} FROM {name}").fetchone()
    before = cursor.execute("SELECT count(*) FROM _before").fetchone()[0]
    if rows > max(settings.max_rows_per_table, before):
        raise AppError("too_many_rows", f"That would give the table {rows:,} rows.",
                       f"A table can have {settings.max_rows_per_table:,} rows.", 413)
    if size > settings.session_disk_mb * 1024 * 1024:
        raise AppError("too_much_data", "That would make the table too large.",
                       "Add fewer or shorter values.", 413)


def _compare(cursor, name, before, after, to_json) -> dict:
    """Pair rows by their internal id to see exactly what the change did."""
    old, new = dict(before), dict(after)
    shared = [c for c, kind in before if new.get(c) == kind]
    changed = " OR ".join(f"b.{_quote(c)} IS DISTINCT FROM a.{_quote(c)}" for c in shared)
    source = f"_before b FULL JOIN (SELECT rowid AS _rid2, * FROM {name}) a ON b._rid = a._rid2"
    condition = "b._rid IS NULL OR a._rid2 IS NULL" + (f" OR {changed}" if changed else "")
    column_changes = [f"Column {c} added ({new[c]})" for c, _ in after if c not in old]
    column_changes += [f"Column {c} removed" for c, _ in before if c not in new]
    column_changes += [f"Column {c} changed from {old[c]} to {new[c]}"
                       for c, _ in after if c in old and old[c] != new[c]]

    counts = cursor.execute(
        f"SELECT count(*) FILTER (WHERE b._rid IS NULL), "
        f"count(*) FILTER (WHERE a._rid2 IS NULL), count(*) FROM {source} WHERE {condition}"
    ).fetchone()
    total_before = cursor.execute("SELECT count(*) FROM _before").fetchone()[0]
    affected = counts[2]
    if column_changes:  # a column change touches every row
        affected, condition = cursor.execute(f"SELECT count(*) FROM {name}").fetchone()[0], "true"
    if not affected and not column_changes:
        raise AppError("no_rows_match", "No rows match this change, so nothing would happen.",
                       "Check the spelling of the value you want to change.", 422)

    columns = [c for c, _ in before] + [c for c, _ in after if c not in old]
    picks = [f"b.{_quote(c)}" if c in old else "NULL" for c in columns]
    picks += [f"a.{_quote(c)}" if c in new else "NULL" for c in columns]
    rows = cursor.execute(
        f"SELECT b._rid IS NOT NULL, a._rid2 IS NOT NULL, {', '.join(picks)} FROM {source} "
        f"WHERE {condition} ORDER BY coalesce(b._rid, a._rid2) LIMIT {SAMPLE_ROWS}").fetchall()
    width = len(columns)
    samples = [{
        "before": [to_json(v) for v in row[2:2 + width]] if row[0] else None,
        "after": [to_json(v) for v in row[2 + width:]] if row[1] else None,
    } for row in rows]
    return {"columns": columns, "samples": samples, "column_changes": column_changes,
            "affected_rows": affected, "added_rows": counts[0], "deleted_rows": counts[1],
            "total_rows": total_before}


def _load(cursor, edit_id: str) -> dict:
    row = cursor.execute("SELECT preview, summary, state, base_version, table_name "
                         "FROM _querious.edits WHERE id = ?", [edit_id]).fetchone()
    if row is None:
        raise AppError("edit_not_found", "That change is not in this session.",
                       "Ask for the change again to get a new preview.", 404)
    return {**json.loads(row[0]), "summary": row[1], "state": row[2], "_base": row[3],
            "table": row[4]}


def get(session, edit_id: str) -> dict:
    with session._db.cursor() as cursor:
        edit = _load(cursor, edit_id)
    edit.pop("_base")
    return edit


def describe(session, edit_id: str, summary: str) -> dict:
    with session._write() as cursor:
        cursor.execute("UPDATE _querious.edits SET summary = ? WHERE id = ?",
                       [summary[:200], edit_id])
    return get(session, edit_id)


def apply(session, edit_id: str) -> dict:
    with session._write() as cursor:
        edit = _load(cursor, edit_id)
        if edit["state"] == "applied":
            return _outcome(cursor, edit)  # a repeated click must not apply it twice
        if edit["state"] != "proposed":
            raise AppError("edit_finished", "This change was already undone.",
                           "Ask for the change again to get a new preview.", 409)
        table = edit["table"]
        if table not in session.active_tables():
            raise AppError("dataset_inactive", f"The dataset with {table} is switched off.",
                           "Switch it on in the sidebar, then apply the change.", 409)
        if _version(cursor, table) != edit["_base"]:
            raise AppError("preview_outdated", "The data changed after this preview was made.",
                           "Ask for the change again to see an up-to-date preview.", 409)
        with _limits(cursor, session.settings):
            cursor.execute(f"CREATE TABLE {_snapshot(edit_id)} AS "
                           f"SELECT * FROM main.{_quote(table)}")
            cursor.execute(edit["sql"])
        cursor.execute("UPDATE _querious.dataset_tables SET version = coalesce(version, 0) + 1 "
                       "WHERE table_name = ?", [table])
        cursor.execute("UPDATE _querious.edits SET state = 'applied', applied_at = ?, "
                       "position = nextval('_querious.edit_order') WHERE id = ?",
                       [times.now(), edit_id])
        old = cursor.execute(
            "SELECT id FROM _querious.edits WHERE table_name = ? AND state = 'applied' "
            "ORDER BY position DESC OFFSET ?", [table, MAX_VERSIONS_PER_TABLE]).fetchall()
        for (old_id,) in old:  # keep disk use bounded
            cursor.execute(f"DROP TABLE IF EXISTS {_snapshot(old_id)}")
            cursor.execute("UPDATE _querious.edits SET state = 'permanent' WHERE id = ?", [old_id])
        edit["state"] = "applied"
        return _outcome(cursor, edit)


def undo(session) -> dict:
    """Put back the version from before the most recent change."""
    with session._write() as cursor:
        row = cursor.execute("SELECT id FROM _querious.edits WHERE state = 'applied' "
                             "ORDER BY position DESC LIMIT 1").fetchone()
        if row is None:
            raise AppError("nothing_to_undo", "There is no change left to undo.",
                           "Changes you apply will appear in the sidebar.", 409)
        edit = _load(cursor, row[0])
        name = f"main.{_quote(edit['table'])}"
        cursor.execute(f"DROP TABLE {name}")
        cursor.execute(f"CREATE TABLE {name} AS SELECT * FROM {_snapshot(row[0])}")
        cursor.execute(f"DROP TABLE {_snapshot(row[0])}")
        cursor.execute("UPDATE _querious.dataset_tables SET version = version + 1 "
                       "WHERE table_name = ?", [edit["table"]])
        cursor.execute("UPDATE _querious.edits SET state = 'undone' WHERE id = ?", [row[0]])
        edit["state"] = "undone"
        return _outcome(cursor, edit)


def _outcome(cursor, edit: dict) -> dict:
    edit.pop("_base", None)
    return {"edit": edit, "changes": applied(cursor)}


def applied(cursor) -> list[dict]:
    """Changes that can be undone, newest first."""
    return [
        {"id": r[0], "table": r[1], "summary": r[2], "applied_at": times.iso(r[3])}
        for r in cursor.execute(
            "SELECT id, table_name, summary, applied_at FROM _querious.edits "
            "WHERE state = 'applied' ORDER BY position DESC").fetchall()]


def forget_table(cursor, table: str):
    """Remove the versions of a table that is being deleted."""
    for (edit_id,) in cursor.execute(
            "SELECT id FROM _querious.edits WHERE table_name = ?", [table]).fetchall():
        cursor.execute(f"DROP TABLE IF EXISTS {_snapshot(edit_id)}")
    cursor.execute("DELETE FROM _querious.edits WHERE table_name = ?", [table])
