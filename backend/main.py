"""HTTP API. Each route is thin: the work happens in modules/."""

import asyncio
import json
import logging
import re
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from anyio.to_thread import current_default_thread_limiter
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Header, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask
from starlette.exceptions import HTTPException
from starlette.middleware.gzip import GZipMiddleware

from modules import cache, llm
from modules.accounts import Accounts
from modules.agents.insights import plain_insights
from modules.chat import ChatService, propose_edit
from modules.config import Settings
from modules.errors import AppError
from modules.sessions import (
    Session,
    SessionStore,
    file_too_large,
    read_pins,
    save_pins,
    save_upload,
    session_not_found,
)
from modules.suggestions import suggest_questions
from modules.visitors import SessionLimit, Traffic, visitor_of
from modules.visualizer import choose_chart

log = logging.getLogger("querious")
KEEP_ALIVE_SECONDS = 10
THREADS = 100
# These do not count as running requests. A chat stream only waits, and its work
# is limited in chat.py.
_UNCOUNTED = {"/health", "/config", "/chat", "/docs", "/openapi.json"}
# These work without logging in.
_OPEN = {"/health", "/config", "/docs", "/openapi.json"}
_SAFE_HEADERS = [
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
    (b"cache-control", b"no-store"),
]


class Compression(GZipMiddleware):
    """Makes replies smaller. Excel files are compressed already."""

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and b"format=xlsx" in scope["query_string"]:
            return await self.app(scope, receive, send)
        await super().__call__(scope, receive, send)


class SafetyMiddleware:
    """Decides whether a request may go ahead before any of its body is read, and
    turns crashes into clear JSON errors.

    It sits inside the CORS middleware so the browser can read both.
    """

    def __init__(self, app, settings: Settings, store: SessionStore):
        self.app = app
        self.settings = settings
        self.store = store
        self.traffic = Traffic()
        self.accounts = Accounts(settings.firebase) if settings.firebase else None

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        started = False

        async def tracked_send(message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                message["headers"] = [*message.get("headers", []), *_SAFE_HEADERS]
            await send(message)

        try:
            headers = dict(scope["headers"])
            self._check_address_and_size(scope, headers)
            user = scope["user"] = None
            if self.accounts and scope["path"] not in _OPEN:
                user = scope["user"] = await self.accounts.user_of(
                    headers.get(b"authorization", b"").decode("latin-1"))
            self._check_session(scope, headers, user.id if user else None)
            address = scope["address"] = visitor_of(scope, self.settings)
            # An account keeps its own share, whatever network it is on.
            visitor = scope["visitor"] = f"account {user.id}" if user and address else address
            if scope["path"] in _UNCOUNTED:
                return await self.app(scope, receive, tracked_send)
            session_id = headers.get(b"x-session-id", b"").decode("latin-1") or f"new-{id(scope)}"
            async with self.traffic.turn(visitor, session_id):
                await self.app(scope, receive, tracked_send)
        except AppError as error:
            await JSONResponse(error.as_dict(), error.status)(scope, receive, tracked_send)
        except Exception:
            log.exception("Unhandled error on %s %s", scope["method"], scope["path"])
            if started:
                raise
            error = AppError("server_error", "Something went wrong on the server.",
                             "Try again. If it keeps happening, check the server log.", 500)
            await JSONResponse(error.as_dict(), error.status)(scope, receive, tracked_send)

    def _check_address_and_size(self, scope, headers):
        host = headers.get(b"host", b"").decode("latin-1").lower()
        name = re.sub(r":\d+$", "", host)
        if "*" not in self.settings.allowed_hosts and name not in self.settings.allowed_hosts:
            raise AppError("wrong_address", "This server does not answer to that address.",
                           "Add the address to ALLOWED_HOSTS in backend/.env.", 400)
        if scope["method"] not in ("POST", "PUT", "PATCH"):
            return
        length = headers.get(b"content-length", b"")
        if not length.isdigit():
            raise AppError("length_required", "The request does not say how large it is.",
                           "Send a Content-Length header.", 411)
        limit = 64 * 1024  # enough for any question or SQL
        if scope["path"] == "/datasets":
            limit += self.settings.max_upload_bytes
        if int(length) > limit:
            raise file_too_large(self.settings) if scope["path"] == "/datasets" else AppError(
                "request_too_large", "The request is too large.", "Send less text.", 413)

    def _check_session(self, scope, headers, account: str | None):
        session_id = headers.get(b"x-session-id", b"").decode("latin-1")
        if scope["path"] in _OPEN or scope["path"] == "/sessions":
            return
        if session_id and not self.store.allows(session_id, account):
            raise session_not_found()  # the same words whether or not it exists
        if not session_id and scope["path"] == "/datasets":
            self.store.get(None)  # raises the matching error


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=20_000)  # it can be SQL
    # Chosen by the browser. Sending the same id again never runs a question twice.
    request_id: str = Field(pattern=r"^[A-Za-z0-9-]{8,64}$")


class SqlRequest(BaseModel):
    sql: str
    # Set when the SQL of an existing answer was edited, to update that answer.
    message_id: str | None = None


class EditRequest(BaseModel):
    """Describe the change in words, or give the SQL directly."""
    request: str | None = Field(default=None, max_length=2_000)
    sql: str | None = None


class ApplyRequest(BaseModel):
    edit_id: str


class PinsRequest(BaseModel):
    pins: list[dict] = Field(max_length=100)


class DatasetUpdate(BaseModel):
    active: bool


def create_app(settings: Settings) -> FastAPI:
    store = SessionStore(settings)
    chat = ChatService(settings)
    new_sessions = SessionLimit(settings)

    @asynccontextmanager
    async def lifespan(_app):
        store.remove_expired()
        store.start_housekeeping()
        current_default_thread_limiter().total_tokens = THREADS
        yield
        chat.close()
        store.close()

    docs = {} if settings.api_docs else {"docs_url": None, "openapi_url": None}
    app = FastAPI(title="Querious API", lifespan=lifespan, redoc_url=None, **docs)
    app.state.store = store
    app.add_middleware(SafetyMiddleware, settings=settings, store=store)
    app.add_middleware(Compression, minimum_size=2_000, compresslevel=4)
    app.add_middleware(  # added last, so it runs first
        CORSMiddleware,
        allow_origins=list(settings.allowed_origins),
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Session-Id"],
        expose_headers=["Content-Disposition"],
    )

    @app.exception_handler(AppError)
    async def app_error(_request: Request, error: AppError):
        return JSONResponse(error.as_dict(), error.status)

    @app.exception_handler(RequestValidationError)
    async def bad_request(_request: Request, error: RequestValidationError):
        first = error.errors()[0]
        field = ".".join(str(p) for p in first["loc"][1:]) or "body"
        return JSONResponse(AppError(
            "invalid_request", f"The request is not valid: {field}: {first['msg']}.",
            "Check the request and send it again.").as_dict(), 422)

    @app.exception_handler(HTTPException)
    async def http_error(_request: Request, error: HTTPException):
        return JSONResponse(AppError(
            "http_error", f"{error.detail}.", "Check the address and method. "
            "The available routes are listed at /docs.").as_dict(), error.status_code)

    def current_session(x_session_id: Annotated[str | None, Header()] = None) -> Session:
        return store.get(x_session_id)

    CurrentSession = Annotated[Session, Depends(current_session)]

    # Plain `def` routes run in a thread pool, so a slow query does not block others.

    @app.post("/sessions", status_code=201)
    def open_session(request: Request, x_session_id: Annotated[str | None, Header()] = None):
        """A new session, or with an account the one that already belongs to it."""
        def count():
            new_sessions.check(request.scope["address"])
        if user := request.scope["user"]:
            session, warnings, created = store.for_account(user.id, x_session_id, count)
        else:
            count()
            session, warnings = store.create()
            created = True
        return {"session_id": session.id, "datasets": session.datasets(),
                "changes": session.changes(), "pins": read_pins(session.folder),
                "warnings": warnings, "created": created}

    @app.get("/pins")
    def get_pins(session: CurrentSession):
        return {"pins": read_pins(session.folder)}

    @app.put("/pins")
    def put_pins(request: PinsRequest, session: CurrentSession):
        save_pins(session.folder, request.pins)
        return {"pins": request.pins}

    @app.delete("/account")
    def delete_account(request: Request):
        """Remove everything stored for the account. The browser then deletes the
        login itself from Firebase."""
        if user := request.scope["user"]:
            store.delete_account(user.id)
        return {"deleted": bool(user)}

    @app.get("/datasets")
    def list_datasets(session: CurrentSession):
        return {"datasets": session.datasets(), "changes": session.changes()}

    @app.post("/datasets", status_code=201)
    def upload_dataset(session: CurrentSession, file: Annotated[UploadFile, File()]):
        session.check_space()
        saved = save_upload(session.folder, file.filename, file.file, settings)
        return session.add_upload(file.filename, saved)

    @app.patch("/datasets/{dataset_id}")
    def update_dataset(dataset_id: str, update: DatasetUpdate, session: CurrentSession):
        return session.set_active(dataset_id, update.active)

    @app.delete("/datasets/{dataset_id}")
    def delete_dataset(dataset_id: str, session: CurrentSession):
        session.remove_dataset(dataset_id)
        return {"datasets": session.datasets(), "changes": session.changes()}

    @app.get("/schema")
    def get_schema(session: CurrentSession, include_inactive: bool = False):
        tables = session.schema(include_inactive)
        active = [t for t in tables if t["active"]]
        return {"tables": tables, "suggested_questions": suggest_questions(active)}

    @app.post("/chat")
    def ask(request: ChatRequest, session: CurrentSession, http: Request):
        question = request.question.strip()
        if not question:
            raise AppError("empty_question", "The question is empty.", "Type a question first.",
                           422)
        job = chat.start(session, request.request_id, question, http.scope["visitor"])
        return StreamingResponse(_follow(job), media_type="text/event-stream", headers={
            "X-Accel-Buffering": "no"})

    @app.post("/sql/run")
    def run_sql(request: SqlRequest, session: CurrentSession):
        result = session.run_query(request.sql)
        chart = choose_chart(result["columns"], result["rows"])
        answer = {"sql": request.sql, "result": result, "chart": chart}
        if request.message_id:
            text = plain_insights("Your edited query", result, chart, [])
            text.pop("follow_ups")  # the ones already on the card still make sense
            answer = {"kind": "answer", **text, **answer, "edited": True}
            session.update_message(request.message_id, answer)
        return answer

    @app.post("/edits/preview")
    def preview_edit(request: EditRequest, session: CurrentSession, http: Request):
        if request.sql:
            return session.preview_edit(request.sql)
        if request.request and request.request.strip():
            chat.check_limits(session.id, http.scope["visitor"])
            return propose_edit(session, request.request.strip(), settings)["edit"]
        raise AppError("empty_edit", "No change was described.",
                       "Say what to change, such as 'set the city to Pune for customer 4'.", 422)

    @app.post("/edits/apply")
    def apply_edit(request: ApplyRequest, session: CurrentSession):
        return session.apply_edit(request.edit_id)

    @app.post("/edits/undo")
    def undo_edit(session: CurrentSession):
        return session.undo_edit()

    @app.get("/history")
    def get_history(session: CurrentSession, answers: bool = False):
        """The list of past questions, or with ?answers=true the latest full replies."""
        if answers:
            return {"messages": session.recent_messages(20)}
        return {"history": session.history()}

    @app.get("/export")
    def export(session: CurrentSession, table: str,
               format: Literal["csv", "xlsx"] = "csv"):
        path = Path(session.export(table, format))
        return FileResponse(path, filename=f"{table}.{format}",
                            background=BackgroundTask(path.unlink, missing_ok=True))

    @app.get("/config")
    def get_config():
        """What the website needs to show the login page. None of it is secret."""
        firebase = settings.firebase
        return {"accounts": firebase and {
            "apiKey": firebase.api_key, "authDomain": firebase.auth_domain,
            "projectId": firebase.project_id}}

    @app.get("/health")
    def health():
        database = _check_storage(store.root)
        source = _check_mysql(settings)
        model = _check_llm(settings)
        healthy = (database["connected"] and source["connected"] is not False
                   and model["connected"])
        return {
            "status": "ok" if healthy else "degraded",
            "database": database,
            "mysql": source,
            "llm": model,
        }

    return app


async def _follow(job):
    """Send a job's events, from the start, as Server-Sent Events."""
    sent, last = 0, time.monotonic()
    while True:
        done = job.done  # read before the events, so none can be missed
        for event in job.events[sent:]:
            yield f"event: {event['event']}\ndata: {json.dumps(event['data'])}\n\n"
            sent, last = sent + 1, time.monotonic()
        if done and sent == len(job.events):
            return
        if time.monotonic() - last > KEEP_ALIVE_SECONDS:
            yield ": keep-alive\n\n"
            last = time.monotonic()
        await asyncio.sleep(0.05)


def _check_llm(settings: Settings) -> dict:
    if not (settings.groq_api_key and settings.llm_model):
        return {"configured": False, "connected": False, "model": settings.llm_model or None,
                "detail": "Set GROQ_API_KEY and LLM_MODEL in backend/.env."}
    key = f"llm_health:{settings.llm_model}:{hash(settings.groq_api_key)}"
    result = cache.get(key)
    if result is None:
        connected, detail = llm.check(settings)
        result = {"configured": True, "connected": connected, "model": settings.llm_model,
                  "detail": detail}
        cache.set(key, result, ttl_seconds=300 if connected else 20)
    return result


def _check_storage(folder: Path) -> dict:
    """Prove that a session could be saved right now."""
    probe = folder / ".health"
    try:
        probe.write_text(json.dumps({"ok": True}))
        probe.unlink()
        return {"connected": True, "detail": "Session storage is writable"}
    except OSError:
        return {"connected": False, "detail": "Session storage is not writable. Check DATA_DIR."}


def _check_mysql(settings: Settings) -> dict:
    if not settings.mysql:
        return {"configured": False, "connected": None,
                "detail": "Not configured. New sessions use the Northwind sample."}
    key = f"mysql_health:{settings.mysql}"
    result = cache.get(key)
    if result is None:  # a real connection, but not on every poll
        from modules import mysql_source
        connected, detail = mysql_source.check(settings.mysql)
        result = {"configured": True, "connected": connected, "detail": detail}
        cache.set(key, result, ttl_seconds=15)
    return result


load_dotenv(Path(__file__).resolve().parent / ".env")
app = create_app(Settings.from_env())
