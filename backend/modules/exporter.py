"""Writes the current version of a table to a CSV or Excel file."""

import csv
import re
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path

BATCH = 10_000
# Characters that Excel files cannot contain.
_ILLEGAL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def write(cursor, path: Path, file_format: str, table: str):
    names = [c[0] for c in cursor.description]
    (_write_xlsx if file_format == "xlsx" else _write_csv)(cursor, path, names, table)


def _batches(cursor):
    while rows := cursor.fetchmany(BATCH):
        yield from rows


def _write_csv(cursor, path: Path, names: list[str], _table: str):
    with path.open("w", newline="", encoding="utf-8-sig") as file:  # the BOM is for Excel
        writer = csv.writer(file)
        writer.writerow(names)
        if not any("TIMESTAMP" in str(c[1]).upper() for c in cursor.description):
            while rows := cursor.fetchmany(BATCH):
                writer.writerows(rows)  # the csv module already writes dates as 2026-12-23
            return
        for row in _batches(cursor):
            writer.writerow([v.isoformat() if isinstance(v, (date, time)) else v for v in row])


def _write_xlsx(cursor, path: Path, names: list[str], table: str):
    import xlsxwriter  # only here, because few sessions export to Excel

    book = xlsxwriter.Workbook(str(path), {
        "constant_memory": True, "nan_inf_to_errors": True, "remove_timezone": True,
        "tmpdir": str(path.parent)})
    day, moment, clock = (book.add_format({"num_format": pattern}) for pattern in
                          ("yyyy-mm-dd", "yyyy-mm-dd hh:mm:ss", "hh:mm:ss"))
    sheet = book.add_worksheet(re.sub(r"[\[\]:*?/\\]", "_", table)[:31])

    def put(row: int, column: int, value):
        kind = type(value)
        if value is None:
            return
        if kind is bool:
            sheet.write_boolean(row, column, value)
        elif kind is float or kind is Decimal or kind is int and abs(value) < 10**15:
            sheet.write_number(row, column, value)
        elif kind is datetime:
            sheet.write_datetime(row, column, value, moment)
        elif kind is date:
            sheet.write_datetime(row, column, value, day)
        elif kind is time:
            sheet.write_datetime(row, column, value, clock)
        else:  # also long whole numbers, which Excel would round
            # write_string never turns text that starts with = into a formula.
            sheet.write_string(row, column, _ILLEGAL.sub("", str(value))[:32_767])

    for column, name in enumerate(names):
        put(0, column, name)
    for number, values in enumerate(_batches(cursor), start=1):
        for column, value in enumerate(values):
            put(number, column, value)
    book.close()
