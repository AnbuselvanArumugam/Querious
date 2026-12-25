"""Times are stored in UTC and sent with their zone, so the browser can show
them correctly wherever the server is."""

from datetime import datetime, timezone


def now() -> datetime:
    """The current UTC time without a zone, as DuckDB stores it."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def iso(value: datetime) -> str:
    return value.replace(tzinfo=timezone.utc).isoformat()
