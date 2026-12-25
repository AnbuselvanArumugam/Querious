"""Turns database values into JSON, and keeps results to a safe size.

A query can return a few rows that are hundreds of megabytes. Without these
limits that would fill the memory of the server and of the browser.
"""

import json
import math
from collections.abc import Iterable
from datetime import date, datetime, timedelta
from datetime import time as clock_time
from decimal import Decimal

MAX_CELL = 10_000  # characters


def to_json(value):
    """Convert a DuckDB value to something JSON can hold."""
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, Decimal):
        value = float(value)
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, (datetime, date, clock_time)):
        return value.isoformat()
    if isinstance(value, timedelta):
        return str(value)
    if isinstance(value, (list, tuple)):
        return [to_json(v) for v in value]
    if isinstance(value, dict):
        return {str(k): to_json(v) for k, v in value.items()}
    if isinstance(value, (bytes, bytearray)):
        return f"<{len(value)} bytes>"
    return str(value)


def cell(value):
    """to_json(), with very long text cut short."""
    value = to_json(value)
    if isinstance(value, (list, dict)):
        text = json.dumps(value)
        return value if len(text) <= MAX_CELL else text[:MAX_CELL] + "\u2026"
    if isinstance(value, str) and len(value) > MAX_CELL:
        return value[:MAX_CELL] + "\u2026"
    return value


def fit(rows: Iterable[list], max_bytes: int) -> list[list]:
    """The first rows that fit in `max_bytes`, and always at least one."""
    kept, size = [], 0
    for row in rows:
        size += len(json.dumps(row))
        if kept and size > max_bytes:
            break
        kept.append(row)
    return kept
