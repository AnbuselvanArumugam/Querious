"""Optional MySQL source. It only ever reads.

Tables are copied into the session's DuckDB database, and everything after
that happens there. This module is the only place that opens a MySQL
connection, and it never sends anything except SELECT and SHOW inside a
read-only transaction.
"""

import logging
from collections.abc import Iterator
from dataclasses import dataclass

import mysql.connector
import pandas as pd

from modules.config import MySQLSettings

log = logging.getLogger("querious")
BATCH_ROWS = 50_000

_TYPES = {
    "tinyint": "SMALLINT", "smallint": "INTEGER", "mediumint": "INTEGER", "int": "BIGINT",
    "integer": "BIGINT", "bigint": "HUGEINT", "float": "DOUBLE", "double": "DOUBLE",
    "date": "DATE", "datetime": "TIMESTAMP", "timestamp": "TIMESTAMP", "year": "INTEGER",
    "bit": "HUGEINT",
}
_BINARY = {"binary", "varbinary", "tinyblob", "blob", "mediumblob", "longblob", "geometry"}
_READ_ONLY_GRANTS = {"SELECT", "SHOW VIEW", "USAGE", "SHOW DATABASES", "PROCESS"}


@dataclass
class MySQLTable:
    name: str
    columns: list[tuple[str, str]]  # (column name, DuckDB type)
    batches: Iterator[pd.DataFrame]


def connect(settings: MySQLSettings, timeout: int = 5):
    return mysql.connector.connect(
        host=settings.host, port=settings.port, user=settings.user,
        password=settings.password, database=settings.database,
        connection_timeout=timeout, use_pure=True)


def check(settings: MySQLSettings) -> tuple[bool, str]:
    """Open a real connection."""
    try:
        connection = connect(settings, timeout=3)
        connection.close()
        return True, "Connected"
    except mysql.connector.Error as error:
        # /health is public, so where the database is only goes to the log.
        log.warning("Could not connect to MySQL on %s (error %s)", settings.host, error.errno)
        return False, "Could not connect. The reason is in the server log."


def _quote(name: str) -> str:
    return "`" + name.replace("`", "``") + "`"


def _duckdb_type(data_type: str, precision, scale) -> str:
    data_type = data_type.lower()
    if data_type == "decimal":
        return f"DECIMAL({precision},{scale})" if precision <= 38 else "DOUBLE"
    return _TYPES.get(data_type, "VARCHAR")


def _cell(value):
    if isinstance(value, (bytes, bytearray)):
        return bytes(value).decode("utf-8", errors="replace")
    if isinstance(value, set):
        return ",".join(sorted(value))
    return value


def write_access_warning(connection) -> str | None:
    """Tell the user when the configured account could change their database."""
    cursor = connection.cursor()
    cursor.execute("SHOW GRANTS")
    grants = [str(row[0]) for row in cursor.fetchall()]
    cursor.close()
    for grant in grants:
        head = grant.upper().removeprefix("GRANT ").split(" ON ")[0]
        # Drop column lists such as SELECT (id, name) before comparing.
        words = {part.split("(")[0].strip() for part in head.split(",")}
        if " ON " in grant.upper() and not words <= _READ_ONLY_GRANTS:
            return ("The MySQL user in .env can change data. Querious only reads, but use a "
                    "user that has just the SELECT permission to be safe.")
    return None


def read_tables(connection, database: str, max_rows: int) -> Iterator[MySQLTable]:
    """Yield each table with its data in batches. Consume batches before moving on."""
    cursor = connection.cursor()
    cursor.execute("START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY")
    cursor.execute(
        "SELECT c.table_name, c.column_name, c.data_type, c.numeric_precision, c.numeric_scale "
        "FROM information_schema.columns c JOIN information_schema.tables t "
        "ON t.table_schema = c.table_schema AND t.table_name = c.table_name "
        "WHERE c.table_schema = %s AND t.table_type = 'BASE TABLE' "
        "ORDER BY c.table_name, c.ordinal_position", (database,))
    tables: dict[str, list] = {}
    for table, column, data_type, precision, scale in cursor.fetchall():
        data_type = str(_cell(data_type)).lower()
        if data_type not in _BINARY:  # pictures and files are no use in a chart
            tables.setdefault(str(_cell(table)), []).append(
                (str(_cell(column)), _duckdb_type(data_type, precision, scale)))
    cursor.close()

    for name, columns in tables.items():
        yield MySQLTable(name, columns, _rows(connection, name, columns, max_rows))


def _rows(connection, table: str, columns, max_rows: int) -> Iterator[pd.DataFrame]:
    names = ", ".join(_quote(c) for c, _ in columns)
    cursor = connection.cursor()
    try:
        cursor.execute(f"SELECT {names} FROM {_quote(table)} LIMIT {int(max_rows) + 1}")
        while rows := cursor.fetchmany(BATCH_ROWS):
            yield pd.DataFrame(
                [[_cell(v) for v in row] for row in rows],
                columns=[f"c{i}" for i in range(len(columns))], dtype=object)
    finally:
        cursor.close()
