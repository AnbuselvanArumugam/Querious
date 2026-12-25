"""Keeps the server fair: nobody can use up the sessions, the questions or the
time that everyone shares.

A visitor is known only by network address. On your own computer there is no
visitor (None), and the limits for each visitor do not apply.
"""

import asyncio
import ipaddress
import threading
import time
from collections import Counter, deque
from contextlib import asynccontextmanager

from modules.config import Settings
from modules.errors import AppError

HOUR = 3600


def visitor_of(scope: dict, settings: Settings) -> str | None:
    """The visitor's address, or None on your own computer."""
    text = scope["client"][0] if scope.get("client") else ""
    if settings.client_ip_header:
        name = settings.client_ip_header.lower().encode()
        text = dict(scope["headers"]).get(name, text.encode()).decode("latin-1")
    try:
        address = ipaddress.ip_address(text.strip())
    except ValueError:
        return text
    if address.is_loopback:
        return None
    if address.version == 6:  # one person usually has a whole /64 block
        return str(ipaddress.ip_network((address, 64), strict=False))
    return str(address)


class SessionLimit:
    """New sessions for each visitor in an hour."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self._opened: dict[str, deque] = {}
        self._lock = threading.Lock()

    def check(self, visitor: str | None):
        if visitor is None:
            return
        with self._lock:
            now = time.monotonic()
            for other, times in list(self._opened.items()):
                while times and now - times[0] > HOUR:
                    times.popleft()
                if not times:
                    del self._opened[other]
            times = self._opened.setdefault(visitor, deque())
            if len(times) >= self.settings.sessions_per_hour:
                raise AppError("too_many_sessions", "Too many sessions were opened from here.",
                               "Wait an hour, then try again.", 429)
            times.append(now)


class Traffic:
    """Requests being worked on right now.

    Requests over a limit wait here for a moment, before they take up one of
    the server's threads. Only the event loop uses this, so it needs no lock.
    """

    PER_SESSION = 8
    SESSIONS_PER_VISITOR = 4
    WAIT_SECONDS = 10

    def __init__(self):
        self._active: Counter = Counter()  # (visitor, session) -> requests

    def _has_room(self, visitor: str | None, session: str) -> bool:
        running = self._active.get((visitor, session), 0)
        if running:
            return running < self.PER_SESSION
        if visitor is None:
            return True
        return sum(1 for v, _ in self._active if v == visitor) < self.SESSIONS_PER_VISITOR

    @asynccontextmanager
    async def turn(self, visitor: str | None, session: str):
        deadline = time.monotonic() + self.WAIT_SECONDS
        while not self._has_room(visitor, session):
            if time.monotonic() > deadline:
                raise AppError("too_busy", "Too many requests are running from here.",
                               "Wait for the others to finish, then try again.", 429)
            await asyncio.sleep(0.05)
        self._active[visitor, session] += 1
        try:
            yield
        finally:
            self._active[visitor, session] -= 1
            self._active += Counter()  # drops entries that reached zero
