"""Proposes a data change. It has no way to apply one."""

from modules import llm
from modules.agents.common import SCHEMA_NOTE, history_messages
from modules.config import Settings

_PROMPT = """You turn a requested data change into one DuckDB statement. The user will see a \
preview and decide whether to apply it.

Reply with a JSON object: {{"sql": "...", "summary": "...", "problem": ""}}
"summary" says what will change in one short sentence, such as "Set the city to Pune for \
customer 4". If the request is unclear or cannot be done, leave "sql" empty and explain in \
"problem" what you need to know.

Rules:
- Exactly one UPDATE, DELETE, INSERT or ALTER TABLE statement on one table.
- ALTER TABLE may only add, rename, retype or drop a column.
- No RETURNING, no ON CONFLICT, no WITH.
- Change only the rows the user described. Never widen a condition. If it is unclear which rows \
they mean, ask in "problem".
- Match text the way it is stored: check the listed values for spelling and case.
- When inserting, name the columns. Leave out values the user did not give.
- No random values or random choice of rows: the preview could not show what would happen.

{note}

Tables:
{schema}"""


def propose(request: str, history: list[dict], schema: str, settings: Settings,
            failures: list[dict] = ()) -> dict:
    messages = [
        {"role": "system", "content": _PROMPT.format(note=SCHEMA_NOTE, schema=schema)},
        *history_messages(history),
        {"role": "user", "content": request},
    ]
    if failures:
        attempts = "\n\n".join(f"SQL: {f['sql']}\nError: {f['error']}" for f in failures)
        messages.append({"role": "user", "content": (
            f"These attempts at the change above failed:\n\n{attempts}\n\n"
            "Fix the cause and reply with the same JSON format.")})
    reply = llm.complete_json(messages, settings)
    return {key: str(reply.get(key) or "").strip() for key in ("sql", "summary", "problem")}
