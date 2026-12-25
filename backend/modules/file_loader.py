"""Turns an uploaded CSV or Excel file into clean, typed DataFrames.

Every value is read as text first and only converted when the whole column
converts without losing anything. That keeps codes such as "00123" intact.
"""

import csv
import re
import warnings
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from modules.errors import AppError
from modules.names import clean_identifier, unique_name

# Text that means "no value", used only when it lets a column become numeric or a date.
_NULL_WORDS = {"null", "nan", "n/a", "#n/a", "none", "-"}

_INT = r"[+-]?(?:0|[1-9]\d{0,17})"
_FLOAT = r"[+-]?(?:(?:0|[1-9]\d*)(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?"
# 1,234,567 and the Indian form 12,34,567.
_GROUPED = r"[+-]?[1-9]\d{0,2}(?:,\d{2,3})*,\d{3}(?:\.\d+)?"
_ISO_DATE = r"\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?)?"
_SLASH_DATE = r"(\d{1,2})[/-](\d{1,2})[/-]\d{4}"

@dataclass
class LoadedTable:
    name: str
    frame: pd.DataFrame
    warnings: list[str] = field(default_factory=list)


def _bad_file(message: str, next_step: str) -> AppError:
    return AppError("unreadable_file", message, next_step)


def load_file(path: Path, filename: str, max_rows: int, max_columns: int,
              max_unzipped_bytes: int) -> list[LoadedTable]:
    extension = Path(filename).suffix.lower()
    stem = clean_identifier(Path(filename).stem, "table", "table")
    if path.stat().st_size == 0:
        raise _bad_file("The file is empty.", "Choose a file that has a header row and data.")

    if extension == ".csv":
        sheets = {"": _read_csv(path, max_rows)}
    elif extension in (".xlsx", ".xls"):
        sheets = _read_excel(path, extension, max_rows, max_unzipped_bytes)
    else:
        raise AppError(
            "unsupported_file", f"Files of type {extension or 'unknown'} are not supported.",
            "Upload a .csv, .xlsx or .xls file.", 415)

    sheets = {name: frame for name, frame in sheets.items() if not frame.empty}
    if not sheets:
        raise _bad_file("The file has no data rows.",
                        "Check that it has a header row with at least one row below it.")

    tables, taken = [], set()
    for sheet, frame in sheets.items():
        if len(frame) > max_rows:
            raise AppError(
                "too_many_rows", f"The file has more than {max_rows:,} rows.",
                "Split it into smaller files, or remove rows you do not need.", 413)
        if len(frame.columns) > max_columns:
            raise AppError(
                "too_many_columns", f"The file has more than {max_columns} columns.",
                "Remove columns you do not need and upload it again.", 413)
        name = stem
        if len(sheets) > 1:
            name = clean_identifier(f"{stem}_{sheet}", stem, "table")
        name = unique_name(name, taken)
        taken.add(name)
        typed, notes = _tidy(frame)
        tables.append(LoadedTable(name, typed, notes))
    return tables


def _read_csv(path: Path, max_rows: int) -> pd.DataFrame:
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        encoding = "utf-16"
    else:
        encoding = "utf-8-sig"
        try:
            raw.decode(encoding)
        except UnicodeDecodeError:
            encoding = "cp1252"
    try:
        sample = raw.decode(encoding, errors="replace")[:20_000]
        if "\x00" in sample:
            raise ValueError("binary data")
        try:
            delimiter = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
        except csv.Error:
            delimiter = ","
        with warnings.catch_warnings():
            # pandas only warns when it drops cells from over-long rows.
            warnings.simplefilter("error", pd.errors.ParserWarning)
            return pd.read_csv(
                path, sep=delimiter, encoding=encoding, dtype=str, index_col=False,
                keep_default_na=False, na_values=[""], nrows=max_rows + 1)
    except pd.errors.EmptyDataError:
        raise _bad_file("The file is empty.",
                        "Choose a file that has a header row and data.") from None
    except (pd.errors.ParserError, pd.errors.ParserWarning) as error:
        where = re.search(r"line (\d+)", str(error))
        place = f"Line {where.group(1)} has" if where else "Some rows have"
        raise _bad_file(
            f"{place} more values than the header row.",
            "Put quotes around values that contain commas, then upload it again.") from None
    except (UnicodeError, ValueError):
        raise _bad_file("This does not look like a CSV text file.",
                        "Save it again as 'CSV UTF-8' and upload the new file.") from None


def _read_excel(path: Path, extension: str, max_rows: int,
                max_unzipped_bytes: int) -> dict[str, pd.DataFrame]:
    try:
        if extension == ".xlsx":
            # A small .xlsx can unpack to gigabytes, so check before opening it.
            with zipfile.ZipFile(path) as archive:
                if sum(i.file_size for i in archive.infolist()) > max_unzipped_bytes:
                    raise AppError(
                        "file_too_large", "The workbook is too large once it is unpacked.",
                        "Remove sheets or rows you do not need, or upload a CSV.", 413)
        with pd.ExcelFile(path, engine="calamine") as book:
            frames = pd.read_excel(
                book, sheet_name=None, dtype=object, keep_default_na=False,
                na_values=[""], nrows=max_rows + 1)
        return {str(name): frame.dropna(how="all") for name, frame in frames.items()}
    except AppError:
        raise
    except Exception:  # a damaged file can fail in many ways
        raise _bad_file(
            f"The file could not be opened as an Excel {extension} workbook.",
            "Open it in Excel, save it as .xlsx without a password and upload it again."
        ) from None


def _tidy(frame: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    columns, notes, taken = {}, [], set()
    for position, original in enumerate(frame.columns, start=1):
        label = "" if str(original).startswith("Unnamed:") else original
        name = unique_name(clean_identifier(label, f"column_{position}", "value"), taken)
        taken.add(name)
        series, note = _infer(frame.iloc[:, position - 1])
        columns[name] = series.reset_index(drop=True)
        if note:
            notes.append(f"Column {name}: {note}")
    return pd.DataFrame(columns), notes


def _infer(series: pd.Series) -> tuple[pd.Series, str | None]:
    """Give a column the narrowest type that keeps every value."""
    values = series.dropna()
    if values.empty:
        return series.astype("string"), None

    kinds = {str} if series.dtype == "string" else {type(v) for v in values}
    if kinds <= {bool}:
        return series.astype("boolean"), None
    if kinds <= {int, float}:
        if all(float(v).is_integer() and abs(v) < 2**53 for v in values):
            return series.map(int, na_action="ignore").astype("Int64"), None
        return series.astype("float64"), None
    if all(issubclass(k, (datetime, date)) for k in kinds):
        parsed = pd.to_datetime(series, errors="coerce")
        if parsed.notna().sum() == len(values):
            return _dates(parsed), None
    if not all(issubclass(k, str) for k in kinds):
        return series.map(str, na_action="ignore").astype("string"), None

    # Many columns repeat a few values, and then each one only has to be read once.
    if len(series) > 1_000 and series.iloc[:1_000].nunique() < 500:
        codes, distinct = pd.factorize(series)
        if len(distinct) < len(series) / 2:
            # Empty cells have the code -1, which picks the empty value at the end.
            typed, note = _infer_text(pd.Series([*distinct, None], dtype="string"))
            return typed.take(codes), note
    return _infer_text(series.astype("string"))


def _infer_text(text: pd.Series) -> tuple[pd.Series, str | None]:
    trimmed = text.str.strip()
    trimmed = trimmed.mask(trimmed.str.lower().isin(_NULL_WORDS) | (trimmed == ""))
    present = trimmed.dropna()
    if present.empty:
        return text, None

    first = present.iloc[:200]

    def every(pattern: str) -> bool:
        # Most patterns fail on the first rows, so only look at the rest when they pass.
        return bool(first.str.fullmatch(pattern).all()
                    and present.str.fullmatch(pattern).all())

    if every(_INT):
        return trimmed.astype("Int64"), None
    if every(_FLOAT):
        if present.str.fullmatch(r"[+-]?\d{19,}").any():
            return text, None  # too long for a number type without losing digits
        return _floats(trimmed), None
    if every(f"{_GROUPED}|{_FLOAT}"):
        return _floats(trimmed.str.replace(",", "", regex=False)), None
    if every(r"(?i:true|false)"):
        return trimmed.str.lower().map(
            {"true": True, "false": False}, na_action="ignore").astype("boolean"), None
    if every(_ISO_DATE):
        parsed = pd.to_datetime(trimmed, format="ISO8601", errors="coerce")
        if parsed.notna().sum() == len(present):
            return _dates(parsed), None
    if every(_SLASH_DATE):
        return _slash_dates(text, trimmed, present)
    return text, None


def _floats(text: pd.Series) -> pd.Series:
    # numpy reads each number exactly as Python does, unlike pandas' own reader.
    values = text.to_numpy(dtype=object, na_value="nan").astype("float64")
    return pd.Series(values, index=text.index)


def _slash_dates(text, trimmed, present) -> tuple[pd.Series, str | None]:
    """12/03/2026 is only converted when some row shows which part is the day."""
    parts = present.str.extract(_SLASH_DATE).astype(int)
    first_is_day, second_is_day = (parts[0] > 12).any(), (parts[1] > 12).any()
    if first_is_day == second_is_day:
        return text, ("kept as text, because it is unclear which part is the day and which "
                      "is the month. Use dates like 2026-12-23 to fix this.")
    order = "%d/%m/%Y" if first_is_day else "%m/%d/%Y"
    parsed = pd.to_datetime(trimmed.str.replace("-", "/"), format=order, errors="coerce")
    if parsed.notna().sum() != len(present):
        return text, "kept as text, because some dates are not valid."
    return _dates(parsed), None


def _dates(parsed: pd.Series) -> pd.Series:
    """Plain dates when no row has a time of day, otherwise timestamps."""
    if (parsed.dropna() == parsed.dropna().dt.normalize()).all():
        return parsed.dt.date.astype(object).where(parsed.notna(), None)
    return parsed
