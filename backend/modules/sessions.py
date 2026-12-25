"""Sessions: one private DuckDB database per visitor.

    DATA_DIR/sessions/<session id>/data.duckdb      tables the user can query
    DATA_DIR/sessions/<session id>/uploads/         original files, never changed

Bookkeeping lives in the `_querious` schema of the same database, which the
validator never lets a query touch. Sessions survive a restart. DuckDB allows
one process per file, so run a single server worker.

`Session` does the work. In production it runs inside its own process, behind
the `RemoteSession` in worker.py, so a runaway query can only hurt itself.
"""

import json
import os
import re
import secrets
import shutil
import threading
import time
from collections.abc import Callable
from contextlib import contextmanager
from pathlib import Path

import duckdb

from modules import edits, exporter, limits, messages, times
from modules.config import BACKEND_DIR, Settings
from modules.errors import AppError
from modules.names import clean_identifier, safe_filename, unique_name
from modules.slots import Slots
from modules.validator import validate_sql
from modules.worker import SPILL_FOLDER

NORTHWIND_SQL = BACKEND_DIR / "sample_data" / "northwind.sql"
_SESSION_ID = re.compile(r"[A-Za-z0-9_-]{43}")
ALLOWED_EXTENSIONS = (".csv", ".xlsx", ".xls")
EXPORT_FORMATS = ("csv", "xlsx")
MB = 1024 * 1024
OWNER_FILE = "owner"  # the account a session belongs to
PINS_FILE = "pins.json"
USED_MARK = "used"  # an empty file in the folder of a session with work in it

_METADATA = """
CREATE SCHEMA IF NOT EXISTS _querious;
CREATE SEQUENCE IF NOT EXISTS _querious.dataset_order;
CREATE TABLE IF NOT EXISTS _querious.datasets (
    id VARCHAR PRIMARY KEY, name VARCHAR, source VARCHAR, active BOOLEAN,
    created_at TIMESTAMP, position BIGINT DEFAULT nextval('_querious.dataset_order'));
CREATE TABLE IF NOT EXISTS _querious.dataset_tables (
    dataset_id VARCHAR, table_name VARCHAR, position INTEGER);
"""


def _quote(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'

MAX_SCHEMA_TEXT = 12_000  # characters, about 3,000 tokens
MAX_LISTED_VALUES = 15


def _worth_listing(value: str) -> bool:
    """Categories and names help the model. Descriptions and phone numbers do not."""
    return len(value) <= 30 and sum(c.isdigit() for c in value) <= len(value) / 2


def _describe(table: dict, choices: dict[str, list[str]], detail: str) -> str:
    """One table on one line, for the model."""
    columns = []
    for i, column in enumerate(table["columns"]):
        text = column["name"]
        if detail != "names":
            text += f" {column['type']}"
        if detail in ("values", "examples"):
            examples = list(dict.fromkeys(
                str(row[i]) for row in table["sample_rows"] if row[i] is not None))[:2]
            every = choices.get(column["name"]) if detail == "values" else None
            # Example ids tell the model nothing.
            shown = every or ([] if re.search(r"(^|_)id$", column["name"]) else examples)
            if shown:
                short = "; ".join(" ".join(str(v).split())[:30] for v in shown)
                text += f" [{'all: ' if every else ''}{short}]"
        columns.append(text)
    return (f"{table['name']} ({table['row_count']} rows, from {table['dataset_name']}): "
            + ", ".join(columns))


class Session:
    def __init__(self, session_id: str, folder: Path, settings: Settings):
        self.id = session_id
        self.folder = folder
        self.settings = settings
        self.uploads = folder / "uploads"
        self.uploads.mkdir(parents=True, exist_ok=True)
        self._write_lock = threading.RLock()
        # Left behind if the process was stopped in the middle of a large sort.
        shutil.rmtree(folder / SPILL_FOLDER, ignore_errors=True)
        self._db = duckdb.connect(str(folder / "data.duckdb"), config={
            # No files, network, extensions or Python variables from SQL.
            "enable_external_access": "false",
            "python_enable_replacements": "false",
            "autoinstall_known_extensions": "false",
            "autoload_known_extensions": "false",
            "allow_community_extensions": "false",
            "memory_limit": f"{settings.session_memory_mb}MB",
            "threads": "2",
            # Large sorts spill to disk. The default lets them take 90% of it.
            "max_temp_directory_size": f"{settings.session_disk_mb}MB",
        })
        for script in (_METADATA, edits.METADATA, messages.METADATA):
            self._db.execute(script)
        # After this, no query can switch the protections off again.
        self._db.execute("SET lock_configuration = true")

    def close(self):
        self._db.close()

    # ---- helpers -------------------------------------------------------

    @contextmanager
    def _write(self):
        """One writer at a time; everything in the block succeeds or none of it."""
        with self._write_lock, self._db.cursor() as cursor:
            cursor.execute("BEGIN TRANSACTION")
            try:
                yield cursor
                cursor.execute("COMMIT")
            except BaseException:
                try:
                    cursor.execute("ROLLBACK")
                except duckdb.Error:
                    pass
                raise

    def _read(self, sql: str, params=None) -> list[tuple]:
        with self._db.cursor() as cursor:
            return cursor.execute(sql, params or []).fetchall()

    @staticmethod
    def _taken_names(cursor) -> set[str]:
        return {r[0].lower() for r in cursor.execute(
            "SELECT table_name FROM _querious.dataset_tables").fetchall()}

    def _add_dataset(self, cursor, name: str, source: str, tables: list[str]) -> str:
        dataset_id = f"ds_{secrets.token_hex(6)}"
        cursor.execute(
            "INSERT INTO _querious.datasets (id, name, source, active, created_at) "
            "VALUES (?, ?, ?, true, ?)", [dataset_id, name, source, times.now()])
        for position, table in enumerate(tables):
            cursor.execute("INSERT INTO _querious.dataset_tables VALUES (?, ?, ?, 0)",
                           [dataset_id, table, position])
        return dataset_id

    def check_space(self):
        """Refuse to store more when this session, or the server, is out of space."""
        if shutil.disk_usage(self.folder).free < self.settings.min_free_disk_mb * MB:
            raise AppError("server_disk_full", "The server is out of storage space.",
                           "Try again later.", 507)
        if self._used_bytes() > self.settings.session_disk_mb * MB:
            with self._write_lock:
                self._read("CHECKPOINT")  # counts the space of removed tables as free
            if self._used_bytes() > self.settings.session_disk_mb * MB:
                raise AppError(
                    "session_full",
                    f"This session has used its {self.settings.session_disk_mb} MB.",
                    "Remove a dataset you no longer need, then try again.", 413)

    def _used_bytes(self) -> int:
        database, block = self._read(
            "SELECT used_blocks, block_size FROM pragma_database_size()")[0]
        return database * block + sum(f.stat().st_size for f in self.uploads.iterdir())

    def mark_used(self):
        (self.folder / USED_MARK).touch()

    # ---- loading data --------------------------------------------------

    def load_sample(self) -> str:
        with self._write() as cursor:
            before = self._main_tables(cursor)
            cursor.execute(NORTHWIND_SQL.read_text(encoding="utf-8"))
            tables = [t for t in self._main_tables(cursor) if t not in before]
            return self._add_dataset(cursor, "Northwind sample", "sample", tables)

    @staticmethod
    def _main_tables(cursor) -> list[str]:
        return [r[0] for r in cursor.execute(
            "SELECT table_name FROM duckdb_tables() WHERE schema_name = 'main' "
            "ORDER BY table_name").fetchall()]

    def load_starting_data(self) -> list[str]:
        """Fill a new session. Returns warnings."""
        if not self.settings.mysql:
            self.load_sample()
            return []
        import mysql.connector
        try:
            return self.copy_from_mysql()
        except (mysql.connector.Error, duckdb.Error, AppError) as error:
            reason = error.message if isinstance(error, AppError) else (
                "The MySQL database could not be read"
                + (f" (error {error.errno})." if hasattr(error, "errno") else "."))
            self.load_sample()
            return [f"{reason} The Northwind sample was loaded instead. "
                    "Check the DB_ settings in backend/.env."]

    def copy_from_mysql(self) -> list[str]:
        """Copy every MySQL table into this session. Returns warnings."""
        from modules import mysql_source  # loaded only when needed, to keep processes small

        config, limit, notes = self.settings.mysql, self.settings.max_rows_per_table, []
        connection = mysql_source.connect(config)
        try:
            if warning := mysql_source.write_access_warning(connection):
                notes.append(warning)
            with self._write() as cursor:
                taken, names = self._taken_names(cursor), []
                for table in mysql_source.read_tables(connection, config.database, limit):
                    name = unique_name(clean_identifier(table.name, "table", "table"), taken)
                    taken.add(name)
                    names.append(name)
                    if self._copy_mysql_table(cursor, name, table, limit):
                        notes.append(f"Only the first {limit:,} rows of {name} were copied.")
                if not names:
                    raise AppError("mysql_empty", "The MySQL database has no tables.",
                                   "Check DB_NAME in backend/.env.")
                self._add_dataset(cursor, f"MySQL: {config.database}", "mysql", names)
        finally:
            connection.close()
        return notes

    @staticmethod
    def _copy_mysql_table(cursor, name: str, table, limit: int) -> bool:
        used, definitions, casts = set(), [], []
        for i, (column, column_type) in enumerate(table.columns):
            clean = unique_name(clean_identifier(column, f"column_{i + 1}", "value"), used)
            used.add(clean)
            definitions.append(f"{_quote(clean)} {column_type}")
            casts.append(f"CAST(c{i} AS {column_type})")
        cursor.execute(f"CREATE TABLE main.{_quote(name)} ({', '.join(definitions)})")
        copied = 0
        for batch in table.batches:
            remaining = limit - copied
            copied += len(batch)
            cursor.register("_incoming", batch.head(remaining))
            cursor.execute(f"INSERT INTO main.{_quote(name)} "
                           f"SELECT {', '.join(casts)} FROM _incoming")
            cursor.unregister("_incoming")
        return copied > limit

    def add_upload(self, filename: str, saved: str) -> dict:
        """Load a file that save_upload() stored, as a new dataset."""
        from modules.file_loader import load_file

        display_name, path = safe_filename(filename), Path(saved)
        try:
            self.check_space()
            tables = load_file(
                path, display_name, self.settings.max_rows_per_table,
                self.settings.max_columns, self.settings.max_upload_bytes * 8)
            with self._write() as cursor:
                count = cursor.execute("SELECT count(*) FROM _querious.datasets").fetchone()[0]
                if count >= self.settings.max_datasets:
                    raise AppError(
                        "too_many_datasets",
                        f"This session already has {count} datasets, which is the limit.",
                        "Remove a dataset you no longer need, then upload again.", 409)
                taken, names, notes = self._taken_names(cursor), [], []
                for table in tables:
                    # A clash gets a new name. An existing table is never replaced.
                    name = unique_name(table.name, taken)
                    if name != table.name:
                        notes.append(f"A table called {table.name} already exists, "
                                     f"so this one was named {name}.")
                    taken.add(name)
                    names.append(name)
                    cursor.register("_incoming", table.frame)
                    cursor.execute(
                        f"CREATE TABLE main.{_quote(name)} AS SELECT * FROM _incoming")
                    cursor.unregister("_incoming")
                    notes += table.warnings
                dataset_id = self._add_dataset(cursor, display_name, "upload", names)
                stored = path.with_name(f"{dataset_id}{path.suffix}")
                path.rename(stored)
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        self.mark_used()
        return {**self.dataset(dataset_id), "warnings": notes}

    # ---- datasets ------------------------------------------------------

    def datasets(self) -> list[dict]:
        rows = self._read(
            "SELECT d.id, d.name, d.source, d.active, d.created_at, t.table_name "
            "FROM _querious.datasets d LEFT JOIN _querious.dataset_tables t "
            "ON t.dataset_id = d.id ORDER BY d.position, t.position")
        counts = {t: self._read(f"SELECT count(*) FROM main.{_quote(t)}")[0][0]
                  for *_, t in rows if t}
        result: dict[str, dict] = {}
        for dataset_id, name, source, active, created_at, table in rows:
            item = result.setdefault(dataset_id, {
                "id": dataset_id, "name": name, "source": source, "active": active,
                "created_at": times.iso(created_at), "tables": [], "row_count": 0})
            item["tables"].append({"name": table, "row_count": counts.get(table, 0)})
            item["row_count"] += counts.get(table, 0)
        return list(result.values())

    def dataset(self, dataset_id: str) -> dict:
        for item in self.datasets():
            if item["id"] == dataset_id:
                return item
        raise AppError("dataset_not_found", "That dataset is not in this session.",
                       "Refresh the list of datasets and try again.", 404)

    def set_active(self, dataset_id: str, active: bool) -> dict:
        self.dataset(dataset_id)
        with self._write() as cursor:
            cursor.execute("UPDATE _querious.datasets SET active = ? WHERE id = ?",
                           [active, dataset_id])
        return self.dataset(dataset_id)

    def remove_dataset(self, dataset_id: str):
        with self._write() as cursor:
            for table in self.dataset(dataset_id)["tables"]:
                edits.forget_table(cursor, table["name"])
                cursor.execute(f"DROP TABLE main.{_quote(table['name'])}")
            cursor.execute("DELETE FROM _querious.dataset_tables WHERE dataset_id = ?",
                           [dataset_id])
            cursor.execute("DELETE FROM _querious.datasets WHERE id = ?", [dataset_id])
        for file in self.uploads.glob(f"{dataset_id}.*"):
            file.unlink()

    def schema(self, include_inactive: bool = False) -> list[dict]:
        """Tables, columns, types, row counts and sample rows."""
        result = []
        for dataset in self.datasets():
            if not (dataset["active"] or include_inactive):
                continue
            for table in dataset["tables"]:
                name = _quote(table["name"])
                with self._db.cursor() as cursor:
                    cursor.execute(f"SELECT * FROM main.{name} LIMIT 5")
                    columns = [{"name": c[0], "type": str(c[1])} for c in cursor.description]
                    rows = [[limits.cell(v) for v in row] for row in cursor.fetchall()]
                    total = cursor.execute(f"SELECT count(*) FROM main.{name}").fetchone()[0]
                result.append({
                    "name": table["name"], "dataset_id": dataset["id"],
                    "dataset_name": dataset["name"], "source": dataset["source"],
                    "active": dataset["active"], "row_count": total,
                    "columns": columns, "sample_rows": rows})
        return result

    def active_tables(self) -> list[str]:
        return [r[0] for r in self._read(
            "SELECT t.table_name FROM _querious.dataset_tables t "
            "JOIN _querious.datasets d ON d.id = t.dataset_id WHERE d.active")]

    def model_context(self) -> dict:
        """The active tables, and a description of them for the agents."""
        tables = self.schema()
        values = {t["name"]: self._common_values(t) for t in tables}
        # Every question pays for this text in tokens, so big schemas lose detail in steps.
        for detail in ("values", "examples", "types", "names"):
            text = "\n".join(_describe(t, values[t["name"]], detail) for t in tables)
            if len(text) <= MAX_SCHEMA_TEXT:
                break
        return {"tables": tables, "schema": text}

    def _common_values(self, table: dict) -> dict[str, list[str]]:
        """All values of text columns that hold only a few, so filters are spelt right."""
        if not 0 < table["row_count"] <= 100_000:
            return {}
        result = {}
        for column in [c["name"] for c in table["columns"] if c["type"] == "VARCHAR"][:15]:
            rows = self._read(f"SELECT DISTINCT {_quote(column)} FROM main.{_quote(table['name'])} "
                              f"WHERE {_quote(column)} IS NOT NULL LIMIT {MAX_LISTED_VALUES + 1}")
            values = sorted(r[0] for r in rows)
            if len(values) <= MAX_LISTED_VALUES and all(map(_worth_listing, values)):
                result[column] = values
        return result

    def export(self, table: str, file_format: str) -> str:
        """Write the current version of a table to a temporary file."""
        if file_format not in EXPORT_FORMATS:
            raise AppError("unsupported_format", f"Cannot export as {file_format}.",
                           "Choose csv or xlsx.", 422)
        names = {r[0] for r in self._read("SELECT table_name FROM _querious.dataset_tables")}
        if table not in names:
            raise AppError("table_not_found", f"There is no table called {table}.",
                           "Refresh the page and choose a table from the list.", 404)
        folder = self.folder / "exports"
        folder.mkdir(exist_ok=True)
        path = folder / f"{secrets.token_hex(8)}.{file_format}"
        with self._db.cursor() as cursor:
            cursor.execute(f"SELECT * FROM main.{_quote(table)}")
            exporter.write(cursor, path, file_format, table)
        return str(path)

    # ---- data changes and conversation ---------------------------------

    def preview_edit(self, sql: str) -> dict:
        return edits.preview(self, sql, limits.cell)

    def describe_edit(self, edit_id: str, summary: str) -> dict:
        return edits.describe(self, edit_id, summary)

    def apply_edit(self, edit_id: str) -> dict:
        self.check_space()
        self.mark_used()
        return edits.apply(self, edit_id)

    def undo_edit(self) -> dict:
        return edits.undo(self)

    def changes(self) -> list[dict]:
        with self._db.cursor() as cursor:
            return edits.applied(cursor)

    def save_message(self, message_id: str, question: str, reply: dict) -> dict:
        self.mark_used()
        return messages.save(self, message_id, question, reply)

    def update_message(self, message_id: str, changes: dict):
        messages.update(self, message_id, changes)

    def get_message(self, message_id: str) -> dict | None:
        return messages.get(self, message_id)

    def recent_messages(self, limit: int) -> list[dict]:
        return messages.recent(self, limit)

    def recent_turns(self, limit: int) -> list[dict]:
        return messages.turns(self, limit)

    def history(self) -> list[dict]:
        return messages.listing(self)

    # ---- read-only queries ---------------------------------------------

    def check_query(self, sql: str):
        valid, message = validate_sql(sql, self.active_tables())
        if not valid:
            raise AppError("sql_rejected", message,
                           "Change the query so it is one SELECT on your active tables.", 422)

    def run_query(self, sql: str) -> dict:
        """The only way SQL from a user or a model reaches the data."""
        self.check_query(sql)
        limit, timeout = self.settings.max_result_rows, self.settings.query_timeout_seconds
        started = time.monotonic()
        with self._db.cursor() as cursor:
            timer = threading.Timer(timeout, cursor.interrupt)
            timer.daemon = True
            timer.start()
            try:
                cursor.execute("BEGIN TRANSACTION READ ONLY")
                cursor.execute(sql)
                columns = [{"name": c[0], "type": str(c[1])} for c in cursor.description]
                rows = cursor.fetchmany(limit + 1)
            except duckdb.InterruptException:
                raise AppError(
                    "query_timeout", f"The query was stopped after {timeout:g} seconds.",
                    "Add a filter or a LIMIT so it reads less data.", 408) from None
            except duckdb.OutOfMemoryException:
                raise AppError(
                    "query_too_large", "The query needed more memory than this session has.",
                    "Add a filter, or group the data so the result is smaller.", 422) from None
            except duckdb.Error as error:
                raise AppError("sql_failed", f"The query could not run. {error}",
                               "Correct the part named in the message and run it again.",
                               422) from None
            finally:
                timer.cancel()
                try:
                    cursor.execute("ROLLBACK")
                except duckdb.Error:
                    pass
        shown = limits.fit(([limits.cell(v) for v in row] for row in rows[:limit]),
                           int(self.settings.max_result_mb * 1024 * 1024))
        return {
            "sql": sql,
            "columns": columns,
            "rows": shown,
            "row_count": len(shown),
            "truncated": len(shown) < len(rows),
            "elapsed_ms": round((time.monotonic() - started) * 1000, 1),
        }


def session_not_found() -> AppError:
    return AppError("session_not_found", "This session does not exist or has expired.",
                    "Start a new session and upload your files again.", 404)


def file_too_large(settings: Settings) -> AppError:
    return AppError("file_too_large", f"The file is larger than {settings.max_upload_mb} MB.",
                    "Remove rows or columns you do not need, or split the file.", 413)


def save_upload(folder: Path, filename: str | None, stream, settings: Settings) -> str:
    """Store an uploaded file under a random name and return its path."""
    extension = Path(safe_filename(filename)).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise AppError(
            "unsupported_file", f"Files of type {extension or 'unknown'} are not supported.",
            "Upload a .csv, .xlsx or .xls file.", 415)
    path, size = folder / "uploads" / f"{secrets.token_hex(8)}{extension}", 0
    path.parent.mkdir(exist_ok=True)
    try:
        with path.open("wb") as target:
            while chunk := stream.read(1024 * 1024):
                size += len(chunk)
                if size > settings.max_upload_bytes:
                    raise file_too_large(settings)
                target.write(chunk)
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    if os.name == "posix":  # on Windows a read-only file could not be removed later
        path.chmod(0o440)
    return str(path)


def read_pins(folder: Path) -> list | None:
    """The charts on the dashboard, or None if none were ever saved."""
    try:
        return json.loads((folder / PINS_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def save_pins(folder: Path, pins: list):
    draft = folder / f"{PINS_FILE}.{secrets.token_hex(4)}"
    draft.write_text(json.dumps(pins), encoding="utf-8")
    draft.replace(folder / PINS_FILE)  # in one step, so it is never half written


class SessionStore:
    """Finds, creates, puts to sleep and expires sessions."""

    IDLE_SECONDS = 600
    UNUSED_SECONDS = 900

    def __init__(self, settings: Settings):
        self.settings = settings
        self.root = settings.data_dir / "sessions"
        self.root.mkdir(parents=True, exist_ok=True)
        self._open: dict[str, Session] = {}
        self._used: dict[str, float] = {}
        self._lock = threading.Lock()
        # So two tabs that open at the same moment do not both create a session.
        self._account_locks = [threading.Lock() for _ in range(64)]
        self._owners = {file.parent.name: file.read_text(encoding="utf-8")
                        for file in self.root.glob(f"*/{OWNER_FILE}")}
        self._stop = threading.Event()
        self._slots = Slots(settings.max_awake_sessions, self._free_a_slot)

    def _connect(self, session_id: str):
        folder = self.root / session_id
        if self.settings.isolate_sessions:
            from modules.worker import RemoteSession
            return RemoteSession(session_id, folder, self.settings, self._slots)
        return Session(session_id, folder, self.settings)

    def for_account(self, account: str, guest_id: str | None,
                    before_create: Callable[[], None]) -> tuple[Session, list[str], bool]:
        """The one session of an account, its warnings, and whether it is new."""
        with self._account_locks[hash(account) % len(self._account_locks)]:
            with self._lock:
                session_id = self._session_of(account)
                if not session_id and guest_id and self.allows(guest_id, None):
                    # Work from before this person had an account becomes theirs.
                    self._set_owner(guest_id, account)
                    session_id = guest_id
            if session_id:
                return self.get(session_id), [], False
            before_create()
            session, warnings = self.create(account)
            return session, warnings, True

    def _session_of(self, account: str) -> str | None:
        return next((s for s, owner in self._owners.items()
                     if owner == account and self.exists(s)), None)

    def _set_owner(self, session_id: str, account: str):
        (self.root / session_id / OWNER_FILE).write_text(account, encoding="utf-8")
        self._owners[session_id] = account

    def allows(self, session_id: str, account: str | None) -> bool:
        """Whether this account, or a guest (None), may open the session."""
        return self.exists(session_id) and self._owners.get(session_id) == account

    def delete_account(self, account: str):
        with self._account_locks[hash(account) % len(self._account_locks)]:
            with self._lock:
                session_id = self._session_of(account)
                session = self._open.pop(session_id, None)
                self._used.pop(session_id, None)
            if not session_id:
                return
            if session:  # outside the lock, because it waits for a running query
                session.close()
            with self._lock:
                self._remove(self.root / session_id)

    def create(self, account: str | None = None) -> tuple[Session, list[str]]:
        self.remove_expired()
        if self._count() >= self.settings.max_sessions:
            self._remove_unused()
        if self._count() >= self.settings.max_sessions:
            raise AppError("server_full", "The server has reached its limit of open sessions.",
                           "Try again later, or raise MAX_SESSIONS in .env.", 503)
        # The id is also the key to the data, so it has to be impossible to guess.
        session_id = secrets.token_urlsafe(32)
        folder = self.root / session_id
        folder.mkdir()
        if account:
            with self._lock:
                self._set_owner(session_id, account)
        session = self._connect(session_id)
        try:
            warnings = session.load_starting_data()
        except BaseException:
            session.close()
            with self._lock:
                self._remove(folder)
            raise
        with self._lock:
            self._open[session_id] = session
            self._used[session_id] = time.monotonic()
        self.sleep_idle()
        return session, warnings

    def get(self, session_id: str | None) -> Session:
        if not session_id:
            raise AppError("session_missing", "The request has no session.",
                           "Create one with POST /sessions and send its id in the "
                           "X-Session-Id header.", 401)
        with self._lock:
            session = self._open.get(session_id)
            folder = self.root / session_id
            if session is None:
                # fullmatch keeps anything like ../ away from the file system.
                if not _SESSION_ID.fullmatch(session_id) or not folder.is_dir():
                    raise session_not_found()
                session = self._open[session_id] = self._connect(session_id)
            if time.time() - folder.stat().st_mtime > 60:
                os.utime(folder)  # so expiry still works after a restart
            self._used[session_id] = time.monotonic()
        self.sleep_idle()
        return session

    def sleep_idle(self):
        """Close processes nobody is using. The next request wakes them again."""
        if not self.settings.isolate_sessions:
            return
        with self._lock:
            awake = [s for s in self._open.values() if s.awake]
        now = time.monotonic()
        for session in awake:
            if now - self._used.get(session.id, 0) > self.IDLE_SECONDS:
                session.sleep()

    def _free_a_slot(self):
        """Put the session that has been idle longest to sleep, if there is one."""
        with self._lock:
            awake = sorted((s for s in self._open.values() if s.awake),
                           key=lambda s: self._used.get(s.id, 0))
        for session in awake:
            if session.sleep():
                return

    def start_housekeeping(self):
        def loop():
            while not self._stop.wait(60):
                try:
                    self.sleep_idle()
                    self.remove_expired()
                except OSError:
                    pass  # try again next minute
        threading.Thread(target=loop, daemon=True).start()

    def exists(self, session_id: str) -> bool:
        return bool(_SESSION_ID.fullmatch(session_id)) and (self.root / session_id).is_dir()

    def _count(self) -> int:
        return sum(1 for p in self.root.iterdir() if p.is_dir())

    def _remove_unused(self):
        """Make room by removing sessions where nothing was ever asked or uploaded."""
        cutoff = time.time() - self.UNUSED_SECONDS
        with self._lock:
            for folder in list(self.root.iterdir()):
                if (folder.is_dir() and not (folder / USED_MARK).exists()
                        and folder.stat().st_mtime < cutoff):
                    self._remove(folder)

    def _remove(self, folder: Path):
        self._used.pop(folder.name, None)
        self._owners.pop(folder.name, None)
        if session := self._open.pop(folder.name, None):
            session.close()
        shutil.rmtree(folder, ignore_errors=True)

    def remove_expired(self):
        now = time.time()
        with self._lock:
            for folder in list(self.root.iterdir()):
                hours = (self.settings.account_ttl_days * 24 if folder.name in self._owners
                         else self.settings.session_ttl_hours)
                if folder.is_dir() and folder.stat().st_mtime < now - hours * 3600:
                    self._remove(folder)

    def close(self):
        self._stop.set()
        with self._lock:
            for session in self._open.values():
                session.close()
            self._open.clear()
