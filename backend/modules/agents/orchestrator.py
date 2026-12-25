"""Decides what a message needs: a question, a data edit or a conversation.

For a question it also writes the first SQL, following the query agent's rules.
That saves a model call on every question. The query agent takes over if the
SQL is missing or has to be corrected.
"""

from modules import llm
from modules.agents.common import SCHEMA_NOTE, SQL_RULES, history_messages
from modules.config import Settings

ROUTES = ("question", "edit", "chat")

_PROMPT = """You route messages in Querious, an app where people ask about their own data tables.

Choose one route:
- "question": the answer comes from the tables. This includes follow-ups that change the previous \
answer, such as "now only the top 3", "by month instead" or "why is that one so high".
- "edit": the user wants to CHANGE stored data: add, update, delete or rename rows or columns. \
Wanting to see fewer rows is a question, not an edit.
- "chat": greetings, thanks, questions about what you can do, or topics unrelated to the tables.

Reply with a JSON object:
{{"route": "question" | "edit" | "chat",
 "request": "the message rewritten so it makes sense without the conversation",
 "sql": "for a question only: SQL that answers it",
 "problem": "for a question the tables cannot answer: one short sentence saying what is missing, \
with sql empty",
 "reply": "for chat only: a short, friendly answer in plain text"}}

In "request", keep every condition from earlier turns that still applies, and never add new ones.
In a chat reply, never state figures from the data, and never say that data was changed.

Rules for "sql":
{rules}

{note}

Tables:
{schema}"""


def route(message: str, history: list[dict], schema: str, settings: Settings) -> dict:
    prompt = _PROMPT.format(rules=SQL_RULES, note=SCHEMA_NOTE, schema=schema)
    reply = llm.complete_json([
        {"role": "system", "content": prompt},
        *history_messages(history),
        {"role": "user", "content": message},
    ], settings)

    def text(key: str) -> str:
        return str(reply.get(key) or "").strip()

    chosen = reply.get("route")
    if chosen not in ROUTES or (chosen == "chat" and not text("reply")):
        chosen = "question"  # the safe default: it can only read
    return {"route": chosen, "request": text("request") or message, "reply": text("reply"),
            "sql": text("sql"), "problem": text("problem")}
