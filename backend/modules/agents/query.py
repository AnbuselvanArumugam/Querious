"""Writes SQL for a question, and corrects it when checking or running fails."""

from modules import llm
from modules.agents.common import SCHEMA_NOTE, SQL_RULES, history_messages
from modules.config import Settings

_PROMPT = """You write DuckDB SQL that answers questions about the tables below.

Reply with a JSON object: {{"sql": "...", "problem": ""}}
If the tables cannot answer the question, reply {{"sql": "", "problem": "one short sentence \
saying what is missing"}}.

Rules:
{rules}

{note}

Tables:
{schema}"""


def write_sql(request: str, history: list[dict], schema: str, settings: Settings,
              failures: list[dict] = ()) -> dict:
    """`failures` holds earlier attempts at this request as {"sql", "error"}."""
    messages = [
        {"role": "system", "content": _PROMPT.format(
            rules=SQL_RULES, note=SCHEMA_NOTE, schema=schema)},
        *history_messages(history),
        {"role": "user", "content": request},
    ]
    if failures:
        attempts = "\n\n".join(f"SQL: {f['sql']}\nError: {f['error']}" for f in failures)
        messages.append({"role": "user", "content": (
            f"These attempts at the question above failed:\n\n{attempts}\n\n"
            "Fix the cause and reply with the same JSON format.")})
    reply = llm.complete_json(messages, settings)
    return {"sql": str(reply.get("sql") or "").strip(),
            "problem": str(reply.get("problem") or "").strip()}
