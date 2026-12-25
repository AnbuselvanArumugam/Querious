"""Runs a Session in its own process.

DuckDB's memory limit does not cover everything a query can allocate, so one
bad query could otherwise take the whole server down. Here the parent watches
the process and stops it if it grows too large, fills too much of the disk or
runs too long. The database
file is safe: DuckDB rolls back whatever was unfinished when it is reopened.
"""

import logging
import multiprocessing
import shutil
import signal
import threading
import time
import traceback
from multiprocessing.reduction import ForkingPickler
from pathlib import Path

import psutil

from modules.config import Settings
from modules.errors import AppError
from modules.slots import Slots

log = logging.getLogger("querious")
_SPAWN = multiprocessing.get_context("spawn")  # the same behaviour on every system
SLOW_CALL_SECONDS = 300  # loading a large file or copying MySQL
MAX_REPLY_BYTES = 100 * 1024 * 1024
SPILL_FOLDER = "data.duckdb.tmp"  # where DuckDB puts sorts that do not fit in memory


def _serve(pipe, session_id: str, folder: Path, settings: Settings):
    signal.signal(signal.SIGINT, signal.SIG_IGN)  # Ctrl+C is handled by the parent
    from modules.sessions import Session

    session = Session(session_id, folder, settings)
    while True:
        try:
            method, args = pipe.recv()
        except (EOFError, OSError):
            break  # the server has gone
        try:
            reply = ForkingPickler.dumps(("ok", getattr(session, method)(*args)))
            # Results are already limited. This is a last guard for the server's memory.
            if len(reply) > MAX_REPLY_BYTES:
                raise AppError("reply_too_large", "The result is too large to show.",
                               "Add a filter, or ask for fewer columns.", 422)
            pipe.send_bytes(reply)
        except AppError as error:
            pipe.send(("error", error))
        except Exception:
            pipe.send(("crash", traceback.format_exc()))
    session.close()


class RemoteSession:
    """Looks like a Session. Every method call runs in the session's process."""

    def __init__(self, session_id: str, folder: Path, settings: Settings, slots: Slots):
        self.id = session_id
        self.folder = folder
        self.settings = settings
        self._slots = slots
        self._lock = threading.Lock()  # one call at a time
        self._process = None
        self._pipe = None
        self._closed = False

    def __getattr__(self, method: str):
        if method.startswith("_"):
            raise AttributeError(method)
        return lambda *args: self._call(method, *args)

    @property
    def awake(self) -> bool:
        return self._process is not None

    def _start(self):
        if self._process is not None:
            if self._process.is_alive():
                return
            self._stop(wait=0)
        self._slots.take()
        try:
            self._pipe, child = _SPAWN.Pipe()
            process = _SPAWN.Process(
                target=_serve, args=(child, self.id, self.folder, self.settings), daemon=True)
            process.start()
        except BaseException:
            self._slots.give_back()
            raise
        self._process = process
        child.close()  # so the pipe reports it when the process ends

    def _spilled_bytes(self) -> int:
        """Temporary disk space in use. DuckDB has its own limit for this, but
        before version 2.0 it let a sort go far over it."""
        total = 0
        try:
            for file in (self.folder / SPILL_FOLDER).iterdir():
                total += file.stat().st_size
        except OSError:
            pass  # nothing spilled, or DuckDB is removing it right now
        return total

    def _stop(self, wait: float = 5):
        if self._process is None:
            return
        self._pipe.close()  # an idle process sees this and closes its database
        self._process.join(wait)
        if self._process.is_alive():
            self._process.kill()
            self._process.join()
        self._process = self._pipe = None
        self._slots.give_back()

    def _call(self, method: str, *args):
        with self._lock:
            if self._closed:  # deleted while this request was waiting
                raise AppError("session_not_found", "This session was removed.",
                               "Reload the page to start a new one.", 404)
            self._start()
            limit = SLOW_CALL_SECONDS
            if method in ("run_query", "preview_edit", "apply_edit"):
                # The session stops these itself. This is for when it cannot.
                limit = self.settings.query_timeout_seconds + 30
            deadline = time.monotonic() + limit
            try:
                self._pipe.send((method, args))
                watch = psutil.Process(self._process.pid)
                while not self._pipe.poll(0.05):
                    if watch.memory_info().rss > self.settings.worker_memory_mb * 1024 * 1024:
                        self._stop(wait=0)
                        raise AppError(
                            "query_too_large", "That needed more memory than a session may use.",
                            "Add a filter, or use a smaller file.", 422)
                    # A little more than DuckDB's own limit, which has a clearer error.
                    if self._spilled_bytes() > self.settings.session_disk_mb * 1.2 * 1024 * 1024:
                        self._stop(wait=0)
                        shutil.rmtree(self.folder / SPILL_FOLDER, ignore_errors=True)
                        raise AppError(
                            "query_too_large", "That needed more disk space than allowed.",
                            "Add a filter so it reads less data.", 422)
                    if time.monotonic() > deadline:
                        self._stop(wait=0)
                        raise AppError("query_timeout", "That took too long and was stopped.",
                                       "Add a filter so it reads less data.", 408)
                status, value = self._pipe.recv()
            except (EOFError, OSError, psutil.Error):
                self._stop(wait=0)
                raise AppError("session_restarted", "This session stopped and was restarted.",
                               "Your data is safe. Try that again.", 503) from None
        if status == "error":
            raise value
        if status == "crash":
            log.error("Session call %s failed:\n%s", method, value)
            raise RuntimeError(f"{method} failed in the session process")
        return value

    def sleep(self) -> bool:
        """Free the memory if nothing is running. Says whether it did."""
        if not self._lock.acquire(blocking=False):
            return False
        try:
            was_awake = self.awake
            self._stop()
            return was_awake
        finally:
            self._lock.release()

    def close(self):
        with self._lock:
            self._closed = True
            self._stop()
