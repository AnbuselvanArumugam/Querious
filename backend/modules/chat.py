"""Runs one chat message from start to finish, and keeps running it if the
browser disconnects.

Each message has an id chosen by the browser. Sending the same id again joins
the work already in progress, or returns the stored answer. A question is never
run twice because a stream dropped.
"""

import hashlib
import json
import logging
import threading
import time
from collections import Counter, OrderedDict, defaultdict, deque
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from modules import own_sql
from modules.agents import editing, insights, orchestrator, query
from modules.config import Settings
from modules.errors import AppError
from modules.suggestions import suggest_questions
from modules.validator import extract_referenced_tables
from modules.visualizer import choose_chart

log = logging.getLogger("querious")

MAX_CORRECTIONS = 3
MAX_QUESTION_LENGTH = 2_000  # SQL may be longer, because the model does not read it
HISTORY_TURNS = 6
JOBS_PER_SESSION = 2
JOBS_PER_VISITOR = 6
EVERYONE = "everyone"
STEPS = {
    "reading_schema": "Reading schema",
    "writing_sql": "Writing SQL",
    "checking": "Checking",
    "running": "Running",
    "explaining": "Explaining",
}
# Errors that a different SQL statement could fix.
_CORRECTABLE = {"sql_rejected", "sql_failed", "query_timeout", "query_too_large"}


class Remembered:
    """Answers to first questions, so that asking the same one of the same data
    again costs no model calls. Suggested questions are asked by almost everyone.

    The key holds the whole description of the tables. The query always runs
    again, and the explanation is only reused if the result is still the same.
    """

    def __init__(self, size: int = 500):
        self._size = size
        self._items: OrderedDict[str, dict] = OrderedDict()
        self._lock = threading.Lock()

    @staticmethod
    def fingerprint(*parts) -> str:
        return hashlib.sha256(json.dumps(parts, default=str).encode()).hexdigest()

    def get(self, key: str | None) -> dict | None:
        with self._lock:
            if key not in self._items:
                return None
            self._items.move_to_end(key)
            return self._items[key]

    def put(self, key: str, item: dict):
        with self._lock:
            self._items[key] = item
            self._items.move_to_end(key)
            if len(self._items) > self._size:
                self._items.popitem(last=False)


_remembered = Remembered()


def answer_message(session, message: str, settings: Settings, step: Callable[[str], None]) -> dict:
    """Return the reply for one message. Raises AppError when it cannot."""
    step("reading_schema")
    context = session.model_context()
    if not context["tables"]:
        raise AppError("no_active_data", "No dataset is switched on, so there is nothing to ask.",
                       "Upload a file or switch on a dataset in the sidebar.", 409)
    history = session.recent_turns(HISTORY_TURNS)
    # Earlier turns can change what a message means, so only first questions count.
    key = None if history else Remembered.fingerprint(
        settings.llm_model, context["schema"], message)
    known = _remembered.get(key)
    decision = known["decision"] if known else orchestrator.route(
        message, history, context["schema"], settings)

    if decision["route"] == "chat":
        return {"kind": "message", "text": decision["reply"]}
    if decision["route"] == "edit":
        return propose_edit(session, decision["request"], settings, step, context, history)
    return _answer_question(session, message, decision, settings, step, context, history,
                            key, known)


def run_own_sql(session, own: own_sql.OwnSql, step: Callable[[str], None]) -> dict:
    """Run SQL the user typed, without the model. A change is only previewed."""
    step("checking")
    if own.is_change:
        return {"kind": "edit", "sql": own.sql, "edit": session.preview_edit(own.sql), "own": True}
    session.check_query(own.sql)
    step("running")
    result = session.run_query(own.sql)
    chart = choose_chart(result["columns"], result["rows"])
    tables = sorted(extract_referenced_tables(own.sql))
    heading = f"Your query on {' and '.join(tables)}" if tables else "Your query"
    text = insights.plain_insights(heading, result, chart, [])
    return {"kind": "answer", **text, "sql": own.sql, "result": result, "chart": chart,
            "corrections": 0, "own": True}


def _with_corrections(write: Callable[[list], dict], run: Callable[[str], dict]):
    """Write SQL and run it, with at most three corrections."""
    failures = []
    for _ in range(1 + MAX_CORRECTIONS):
        draft = write(failures)
        if not draft["sql"]:
            raise AppError("cannot_answer",
                           draft["problem"] or "Your data does not seem to cover that.",
                           "Add the missing detail, or check the Schema page to see what is "
                           "available.", 422)
        try:
            return draft, run(draft["sql"]), len(failures)
        except AppError as error:
            if error.code not in _CORRECTABLE:
                raise
            failures.append({"sql": draft["sql"], "error": error.message})
    failed = AppError(
        "no_working_sql",
        f"I could not write a query that works, after {len(failures)} tries. "
        f"The last problem was: {failures[-1]['error']}",
        "Word the question differently, or name the table and columns you mean.", 422)
    failed.sql = failures[-1]["sql"]
    raise failed


def _answer_question(session, message, decision, settings, step, context, history,
                     key=None, known=None) -> dict:
    request = decision["request"]

    def write(failures):
        step("writing_sql")
        if not failures and (decision["sql"] or decision["problem"]):
            return decision  # the orchestrator already wrote the first attempt
        return query.write_sql(request, history, context["schema"], settings, failures)

    def run(sql):
        step("checking")
        session.check_query(sql)
        step("running")
        return session.run_query(sql)

    draft, result, corrections = _with_corrections(write, run)
    chart = choose_chart(result["columns"], result["rows"])
    step("explaining")
    fallback = [q for q in suggest_questions(context["tables"]) if q != message]
    seen = Remembered.fingerprint(result["columns"], result["rows"][:1_000], result["row_count"])
    if known and known["seen"] == seen and not corrections:
        text = known["text"]
    else:
        text = insights.explain(request, draft["sql"], result, chart, fallback, settings)
        plain = insights.plain_insights(request, result, chart, fallback)
        # Not kept if it needed corrections, or if the model could not explain it.
        if key and not corrections and result["row_count"] <= 1_000 and text != plain:
            _remembered.put(key, {"decision": decision, "seen": seen, "text": text})
    return {"kind": "answer", **text, "sql": draft["sql"], "result": result, "chart": chart,
            "corrections": corrections}


def propose_edit(session, request, settings, step=lambda _name: None, context=None,
                 history=()) -> dict:
    """Ask the editing agent for a change and preview it. Nothing is applied."""
    context = context or session.model_context()

    def write(failures):
        step("writing_sql")
        return editing.propose(request, history, context["schema"], settings, failures)

    def run(sql):
        step("checking")
        return session.preview_edit(sql)

    draft, preview, _ = _with_corrections(write, run)
    preview = session.describe_edit(preview["edit_id"], draft["summary"] or "Change the data")
    return {"kind": "edit", "sql": draft["sql"], "edit": preview}


class Job:
    """One message being answered. Any number of streams can follow it."""

    def __init__(self, session_id: str = "", visitor: str | None = None):
        self.session_id = session_id
        self.visitor = visitor
        self.events: list[dict] = []
        self.done = False
        self.finished_at = 0.0

    def emit(self, event: dict):
        self.events.append(event)

    def step(self, name: str):
        self.emit({"event": "step", "data": {"step": name, "label": STEPS[name]}})

    def finish(self):
        self.finished_at = time.monotonic()
        self.done = True


class ChatService:
    KEEP_FINISHED_SECONDS = 600

    def __init__(self, settings: Settings):
        self.settings = settings
        self._jobs: dict[tuple[str, str], Job] = {}
        self._lock = threading.Lock()
        self._pool = ThreadPoolExecutor(max_workers=32, thread_name_prefix="chat")
        self._recent: dict[str, deque] = defaultdict(deque)
        self._today = 0
        self._asked: Counter = Counter()  # questions today, by visitor

    def start(self, session, request_id: str, question: str, visitor: str | None = None) -> Job:
        """Start answering, or join the job that already has this id."""
        key = (session.id, request_id)
        with self._lock:
            now = time.monotonic()
            for old, job in list(self._jobs.items()):
                if job.done and now - job.finished_at > self.KEEP_FINISHED_SECONDS:
                    del self._jobs[old]
            if key in self._jobs:
                return self._jobs[key]
            running = [j for j in self._jobs.values() if not j.done]
            if (sum(j.session_id == session.id for j in running) >= JOBS_PER_SESSION
                    or visitor and sum(j.visitor == visitor for j in running) >= JOBS_PER_VISITOR):
                raise AppError("too_busy", "Other questions from here are still being answered.",
                               "Wait for them to finish, then ask again.", 429)
            job = self._jobs[key] = Job(session.id, visitor)
        self._pool.submit(self._run, job, session, request_id, question)
        return job

    def check_limits(self, session_id: str, visitor: str | None = None):
        """Protect the API key from being used up by one visitor or by a flood."""
        with self._lock:
            now, day = time.monotonic(), int(time.time() // 86_400)
            recent = self._recent[session_id]
            while recent and now - recent[0] > 60:
                recent.popleft()
            if len(recent) >= self.settings.questions_per_minute:
                raise AppError("too_many_questions", "That is a lot of questions in one minute.",
                               "Wait a minute, then ask again.", 429)
            if day != self._today:
                self._today = day
                self._asked.clear()
            if visitor and self._asked[visitor] >= self.settings.questions_per_visitor:
                raise AppError("visitor_limit", "You have asked all the questions you can today.",
                               "Come back tomorrow.", 429)
            if self._asked[EVERYONE] >= self.settings.questions_per_day:
                raise AppError("daily_limit", "This server has answered all it can today.",
                               "Come back tomorrow, or raise QUESTIONS_PER_DAY in .env.", 429)
            recent.append(now)
            self._asked[EVERYONE] += 1
            if visitor:
                self._asked[visitor] += 1
            for other in [s for s, t in self._recent.items() if not t or now - t[-1] > 60]:
                del self._recent[other]

    def _run(self, job: Job, session, request_id: str, question: str):
        try:
            stored = session.get_message(request_id)
            if stored is None:
                reply = self._own_sql(job, session, question)
                if reply is None:
                    if len(question) > MAX_QUESTION_LENGTH:
                        raise AppError("question_too_long", "That question is too long.",
                                       f"Use at most {MAX_QUESTION_LENGTH:,} characters.", 422)
                    # Not saved: a flood of refused questions must not push out the history.
                    self.check_limits(session.id, job.visitor)
                    reply = self._reply(job, session, question)
                stored = session.save_message(request_id, question, reply)
            job.emit({"event": "result", "data": stored})
        except AppError as error:  # over a limit, or the session is not usable
            job.emit({"event": "result", "data": {
                "id": request_id, "question": question, "kind": "error", **error.as_dict()}})
        except Exception:
            log.exception("A chat job failed")
            error = AppError("server_error", "Something went wrong on the server.",
                             "Ask again. If it keeps happening, check the server log.", 500)
            job.emit({"event": "result", "data": {
                "id": request_id, "question": question, "kind": "error", **error.as_dict()}})
        finally:
            job.finish()

    def _own_sql(self, job: Job, session, text: str) -> dict | None:
        """The reply to SQL typed in the chat, or None if the text is a question."""
        own = own_sql.find(text, session.active_tables())
        if own is None:
            return None
        try:
            return run_own_sql(session, own, job.step)
        except AppError as error:
            if not own.is_certain and error.code in _CORRECTABLE:
                return None  # "Select customers from London" was a question after all
            return {"kind": "error", **error.as_dict(), "sql": own.sql, "own": True}

    def _reply(self, job: Job, session, question: str) -> dict:
        try:
            return answer_message(session, question, self.settings, job.step)
        except AppError as error:
            reply = {"kind": "error", **error.as_dict()}
            if sql := getattr(error, "sql", None):
                reply["sql"] = sql
            return reply

    def close(self):
        self._pool.shutdown(wait=False, cancel_futures=True)
