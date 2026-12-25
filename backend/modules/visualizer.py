"""Chooses a chart from the shape of a result. Plain code, no model."""

import re

_NUMERIC = ("TINYINT", "SMALLINT", "INTEGER", "BIGINT", "HUGEINT", "UTINYINT", "USMALLINT",
            "UINTEGER", "UBIGINT", "UHUGEINT", "BIGNUM", "FLOAT", "DOUBLE", "DECIMAL")
_TIME_WORDS = {"date", "day", "week", "month", "quarter", "year"}
_TIME_TEXT = re.compile(r"\d{4}([-/ ]?(Q[1-4]|W?\d{1,2})([-/]\d{1,2})?)?")
MAX_BARS = 200


def _is_number(column: dict) -> bool:
    return column["type"].split("(")[0].upper() in _NUMERIC


def _is_id(column: dict) -> bool:
    name = column["name"].lower()
    return name == "id" or name.endswith("_id")


def _is_time(column: dict, values: list) -> bool:
    if column["type"].upper().startswith(("DATE", "TIMESTAMP")):
        return True
    words = set(re.split(r"[_\W]+", column["name"].lower()))
    present = [v for v in values if v is not None]
    if not present or not words & _TIME_WORDS:
        return False
    if all(isinstance(v, str) for v in present):
        return all(_TIME_TEXT.fullmatch(v) for v in present)
    return all(isinstance(v, int) and not isinstance(v, bool)
               and (1 <= v <= 53 or 1800 <= v <= 2200) for v in present)


def choose_chart(columns: list[dict], rows: list[list]) -> dict:
    """Return the chart type, the types the user may switch to, and which
    column positions to use. `x` can be two columns, such as first and last name."""
    table = {"type": "table", "options": ["table"], "x": [], "y": []}
    if not rows or not columns:
        return table

    values = [[row[i] for row in rows] for i in range(len(columns))]
    times = [i for i, c in enumerate(columns) if _is_time(c, values[i])]
    numbers = [i for i, c in enumerate(columns)
               if _is_number(c) and not _is_id(c) and i not in times
               and any(v is not None for v in values[i])]
    texts = [i for i, c in enumerate(columns) if c["type"].upper().startswith("VARCHAR")]
    ids = [i for i, c in enumerate(columns) if _is_id(c)]
    if not numbers:
        return table

    def unique(positions):
        labels = [tuple(row[i] for i in positions) for row in rows]
        return len(set(labels)) == len(labels)

    if len(rows) == 1:
        if len(columns) <= 2 and len(numbers) == 1:
            x = [i for i in range(len(columns)) if i not in numbers]
            return {"type": "value", "options": ["value", "table"], "x": x, "y": numbers}
        return {**table, "options": ["table"]}

    if times and unique(times[:1]):
        return {"type": "line", "options": ["line", "bar", "table"], "x": times[:1], "y": numbers}
    for x in ([texts[:1], texts[:2]] if texts else []) + ([ids[:1]] if ids else []):
        if x and unique(x):
            if len(rows) > MAX_BARS:
                return table
            return {"type": "bar", "options": ["bar", "line", "table"], "x": x, "y": numbers}
    return table
