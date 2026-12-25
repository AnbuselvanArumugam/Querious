"""The conversation, stored with the session so it survives a reload."""

import json

from modules import edits, limits, times
from modules.errors import AppError

METADATA = """
CREATE SEQUENCE IF NOT EXISTS _querious.message_order;
CREATE TABLE IF NOT EXISTS _querious.messages (
    id VARCHAR PRIMARY KEY, question VARCHAR, kind VARCHAR, sql VARCHAR, reply VARCHAR,
    created_at TIMESTAMP, position BIGINT DEFAULT nextval('_querious.message_order'));
"""
MAX_MESSAGES = 500
MAX_STORED_ROWS = 1_000
MAX_STORED_BYTES = 1024 * 1024


def _trim(reply: dict) -> dict:
    result = reply.get("result")
    if not result:
        return reply
    rows = limits.fit(result["rows"][:MAX_STORED_ROWS], MAX_STORED_BYTES)
    if len(rows) < len(result["rows"]):
        result = {**result, "rows": rows, "row_count": len(rows), "truncated": True}
    return {**reply, "result": result}


def _build(session, row) -> dict:
    message_id, question, reply, created_at = row
    message = {"id": message_id, "question": question, "created_at": times.iso(created_at),
               **json.loads(reply)}
    if message["kind"] == "edit":
        try:  # the preview may have been applied or undone since
            message["edit"] = edits.get(session, message["edit"]["edit_id"])
        except AppError:
            message["edit"]["state"] = "removed"
    return message


def save(session, message_id: str, question: str, reply: dict) -> dict:
    with session._write() as cursor:
        cursor.execute(
            "INSERT INTO _querious.messages (id, question, kind, sql, reply, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            [message_id, question, reply["kind"], reply.get("sql"), json.dumps(_trim(reply)),
             times.now()])
        cursor.execute(
            "DELETE FROM _querious.messages WHERE position <= "
            "(SELECT max(position) FROM _querious.messages) - ?", [MAX_MESSAGES])
    return {**get(session, message_id), **reply}


def update(session, message_id: str, changes: dict):
    """Replace parts of a stored answer, after its SQL was edited."""
    with session._write() as cursor:
        row = cursor.execute("SELECT reply FROM _querious.messages WHERE id = ?",
                             [message_id]).fetchone()
        if row is None:
            raise AppError("message_not_found", "That answer is no longer in the history.",
                           "Ask the question again.", 404)
        reply = {**json.loads(row[0]), **changes}
        cursor.execute(
            "UPDATE _querious.messages SET reply = ?, sql = ?, kind = ? WHERE id = ?",
            [json.dumps(_trim(reply)), reply.get("sql"), reply["kind"], message_id])


def get(session, message_id: str) -> dict | None:
    rows = session._read("SELECT id, question, reply, created_at FROM _querious.messages "
                         "WHERE id = ?", [message_id])
    return _build(session, rows[0]) if rows else None


def recent(session, limit: int) -> list[dict]:
    """Full replies, oldest first, for showing the conversation again."""
    rows = session._read("SELECT id, question, reply, created_at FROM _querious.messages "
                         "ORDER BY position DESC LIMIT ?", [limit])
    return [_build(session, row) for row in reversed(rows)]


def listing(session) -> list[dict]:
    """Past questions and SQL, newest first, without the results."""
    return [
        {"id": r[0], "question": r[1], "kind": r[2], "sql": r[3], "created_at": times.iso(r[4]),
         "succeeded": r[2] != "error"}
        for r in session._read("SELECT id, question, kind, sql, created_at "
                               "FROM _querious.messages ORDER BY position DESC")]


def turns(session, limit: int) -> list[dict]:
    """What the agents need to understand a follow-up. Failed turns are left out."""
    rows = session._read(
        "SELECT question, reply FROM _querious.messages WHERE kind <> 'error' "
        "ORDER BY position DESC LIMIT ?", [limit])
    result = []
    for question, raw in reversed(rows):
        reply = json.loads(raw)
        turn = {"question": question, "kind": reply["kind"], "sql": reply.get("sql"),
                "heading": reply.get("heading"), "own": reply.get("own"),
                "explanation": reply.get("explanation") or reply.get("text")}
        if reply["kind"] == "edit":
            turn["explanation"] = reply["edit"].get("summary")
        result.append(turn)
    return result
