"""Tiny in-memory TTL cache.

The schema (table/column list) rarely changes while the app is running, but
schema_extractor.get_schema_string() opening a fresh MySQL connection and
running SHOW TABLES + DESCRIBE for every table on every single /api/query
call is wasteful. This cache lets us reuse that result for a short window
instead of hitting the database every time.

Guarded by a lock because FastAPI can serve requests from multiple threads
(each request handler for a sync `def` endpoint runs in a threadpool), so
without a lock two concurrent requests could race on reading/writing/
expiring the same key.

Not distributed and not persisted — it's process-local, which is fine for a
single-instance FastAPI app. If you deploy multiple worker processes behind
a load balancer, swap this for something shared (e.g. Redis) or accept that
each worker keeps its own cache.
"""

import threading
import time

_store = {}
_lock = threading.Lock()


def get(key):
    with _lock:
        entry = _store.get(key)
        if entry is None:
            return None

        value, expires_at = entry
        if expires_at is not None and time.time() > expires_at:
            del _store[key]
            return None

        return value


def set(key, value, ttl_seconds=60):
    """Store a value. ttl_seconds=None means it never expires on its own
    (use invalidate() / clear() to drop it manually)."""
    expires_at = time.time() + ttl_seconds if ttl_seconds is not None else None
    with _lock:
        _store[key] = (value, expires_at)


def invalidate(key):
    with _lock:
        _store.pop(key, None)


def clear():
    with _lock:
        _store.clear()


# Alias — main.py calls cache.delete(); invalidate() is the canonical name
def delete(key):
    invalidate(key)
