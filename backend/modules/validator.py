"""Decides whether a piece of SQL may run on the read-only query path.

The SQL is parsed, never pattern-matched, so words inside strings and the
REPLACE() function are fine. Two independent parsers have to agree:

1. sqlglot gives a syntax tree. We check it is one read-only query, that every
   table is one the user has active, and that nothing reads files or settings.
2. DuckDB's own parser gives its view of the statement count, type and tables.
   This catches anything the two parsers would read differently.

This is the first layer. sessions.py also runs every query in a read-only
transaction, in a database that has file and network access switched off.
"""

import json
import re

import duckdb
import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

# Statement types that must not appear anywhere in the tree, even nested.
_FORBIDDEN_NODES = tuple(
    getattr(exp, name)
    for name in (
        "Insert", "Update", "Delete", "Merge", "Create", "Drop", "Alter", "TruncateTable",
        "Copy", "Command", "Into", "Set", "Pragma", "Attach", "Detach", "Use", "Show",
        "Describe", "Summarize", "Transaction", "Commit", "Rollback", "Kill", "Grant",
        "Install", "Export", "LoadData", "Execute", "Analyze",
    )
    if hasattr(exp, name)
)
# Functions that reveal or change server state instead of reading the user's data.
_FORBIDDEN_FUNCTIONS = {
    "current_setting", "getvariable", "getenv", "nextval", "currval", "setseed",
    "write_log", "sleep_ms", "query", "query_table",
}
# The only functions allowed where a table name would go.
_SAFE_TABLE_FUNCTIONS = (exp.GenerateSeries, exp.Unnest)
_SAFE_DUCKDB_TABLE_FUNCTIONS = {"generate_series", "range", "unnest"}

# These can build gigabytes from a few characters of SQL, and DuckDB's memory
# limit does not count that memory, so one query could take the server down.
_BLOCKED_GROWTH = {"repeat", "list_resize", "array_resize"}
_CAPPED_GROWTH = {"lpad": 1_000, "rpad": 1_000, "range": 1_000_000, "generate_series": 1_000_000}
_FORMATTERS = {"format", "printf"}

# Holds no data. It is only used for its parser.
_PARSER = duckdb.connect(":memory:", config={
    "enable_external_access": "false", "python_enable_replacements": "false"})

# Functions that give a different answer each time, such as random() and uuid().
_VOLATILE = {row[0] for row in _PARSER.execute(
    "SELECT DISTINCT function_name FROM duckdb_functions() WHERE stability = 'VOLATILE'"
).fetchall()} | {"random", "rand", "randn", "uuid", "gen_random_uuid"}

MAX_SQL_LENGTH = 20_000


def _function_name(node: exp.Expression) -> str:
    name = node.name if isinstance(node, exp.Anonymous) else node.sql_name()
    return name.lower()


def _with_clause(node: exp.Expression) -> exp.With | None:
    # sqlglot has used both spellings for this argument.
    return node.args.get("with_") or node.args.get("with")


def _is_cte_reference(table: exp.Table) -> bool:
    """True if this name refers to a WITH clause that is in scope at this point.

    Scope matters: a CTE defined inside one subquery must not make the same
    name acceptable somewhere else in the statement.
    """
    if table.db or table.catalog:
        return False
    name = table.name.lower()
    child, parent = table, table.parent
    while parent is not None:
        if isinstance(parent, exp.With):
            # Inside a WITH clause: only earlier CTEs are visible, plus the
            # CTE itself when the clause is recursive.
            for cte in parent.expressions:
                if cte is child:
                    if parent.args.get("recursive") and cte.alias.lower() == name:
                        return True
                    break
                if cte.alias.lower() == name:
                    return True
        else:
            clause = _with_clause(parent)
            if clause is not None and clause is not child:
                if any(cte.alias.lower() == name for cte in clause.expressions):
                    return True
        child, parent = parent, parent.parent
    return False


def _parse(sql: str) -> list[exp.Expression]:
    return [s for s in sqlglot.parse(sql, read="duckdb") if s is not None]


def _real_tables(tree: exp.Expression) -> list[exp.Table]:
    return [
        t for t in tree.find_all(exp.Table)
        if isinstance(t.this, exp.Identifier) and not _is_cte_reference(t)
    ]


def extract_referenced_tables(sql: str) -> set[str]:
    """Names of the real tables a statement reads, without CTE names."""
    try:
        return {t.name for tree in _parse(sql) for t in _real_tables(tree)}
    except SqlglotError:
        return set()


def validate_sql(sql: str, allowed_tables) -> tuple[bool, str]:
    """Return (is_valid, message). `allowed_tables` is always required."""
    if not sql or not sql.strip():
        return False, "The query is empty."
    if len(sql) > MAX_SQL_LENGTH:
        return False, f"The query is longer than {MAX_SQL_LENGTH:,} characters."

    allowed = {t.lower() for t in allowed_tables}

    try:
        statements = _parse(sql)
    except (SqlglotError, RecursionError) as error:
        detail = ""
        if isinstance(error, SqlglotError) and getattr(error, "errors", None):
            first = error.errors[0]
            detail = f" Line {first.get('line')}: {first.get('description')}"
        return False, f"The SQL could not be parsed.{detail}"

    if not statements:
        return False, "The query is empty."
    if len(statements) > 1:
        return False, "Only one statement can run at a time."

    tree = statements[0]
    # Look for forbidden parts first so the message names the real problem.
    for node in tree.walk():
        if isinstance(node, _FORBIDDEN_NODES):
            word = sql.split()[0].upper() if node is tree else type(node).__name__.upper()
            return False, f"Only read-only SELECT queries can run here, and this uses {word}."
    if not isinstance(tree, exp.Query):
        return False, "Only read-only SELECT queries can run here."

    for node in tree.find_all(exp.Func):
        name = _function_name(node)
        if name in _FORBIDDEN_FUNCTIONS or name.startswith(("read_", "pragma_", "duckdb_")):
            return False, f"The function {name}() is not available."

    for node in tree.find_all(exp.Table, exp.Lateral):
        source = node.this
        if isinstance(source, exp.Identifier):
            continue
        if isinstance(source, exp.Func) and not isinstance(source, _SAFE_TABLE_FUNCTIONS):
            return False, f"The function {_function_name(source)}() cannot be used as a table."

    unknown = set()
    for table in _real_tables(tree):
        if table.catalog or table.db.lower() not in ("", "main"):
            unknown.add(".".join(p.name for p in table.parts))
        elif table.name.lower() not in allowed:
            unknown.add(table.name)
    if unknown:
        return False, _unknown_tables_message(unknown, allowed)

    return _check_with_duckdb(sql, allowed, {t.name.lower() for t in _real_tables(tree)})


def _unknown_tables_message(unknown, allowed) -> str:
    names = ", ".join(sorted(unknown))
    available = ", ".join(sorted(allowed)) or "none, because no dataset is active"
    return f"Table not found in the active datasets: {names}. Available tables: {available}."


_EDIT_TYPES = {
    exp.Update: duckdb.StatementType.UPDATE,
    exp.Delete: duckdb.StatementType.DELETE,
    exp.Insert: duckdb.StatementType.INSERT,
    exp.Alter: duckdb.StatementType.ALTER,
}
_COLUMN_CHANGES = (exp.ColumnDef, exp.RenameColumn, exp.AlterColumn, exp.Drop)
_ONE_CHANGE = "A data change must be one UPDATE, DELETE, INSERT or ALTER TABLE statement."

_NO_RANDOM = ("Random values cannot be used in a data change, because the preview could not show "
              "exactly what would happen.")


def validate_edit(sql: str, allowed_tables) -> tuple[str | None, str]:
    """Check a statement for the editing path. Return (table it changes, message)."""
    if not sql or not sql.strip() or len(sql) > MAX_SQL_LENGTH:
        return None, _ONE_CHANGE
    allowed = {t.lower() for t in allowed_tables}
    try:
        statements = _parse(sql)
    except (SqlglotError, RecursionError):
        return None, "The SQL could not be parsed."
    if len(statements) != 1 or type(statements[0]) not in _EDIT_TYPES:
        return None, _ONE_CHANGE
    tree = statements[0]

    changes = ()
    if isinstance(tree, exp.Alter):
        changes = tuple(tree.args.get("actions") or ())
        columns_only = all(
            isinstance(c, _COLUMN_CHANGES)
            and (not isinstance(c, exp.Drop) or c.args.get("kind") == "COLUMN") for c in changes)
        if tree.args.get("kind") != "TABLE" or not changes or not columns_only:
            return None, "ALTER TABLE can only add, rename, retype or drop a column."
    for node in tree.walk():
        if node is tree or any(node is c for c in changes):
            continue
        if isinstance(node, (exp.Returning, exp.OnConflict, exp.With)):
            return None, "RETURNING, ON CONFLICT and WITH cannot be used in a data change."
        if isinstance(node, exp.TableSample):
            return None, _NO_RANDOM
        if isinstance(node, _FORBIDDEN_NODES):
            return None, _ONE_CHANGE
        if isinstance(node, exp.Func):
            name = _function_name(node)
            if name in _VOLATILE:
                return None, _NO_RANDOM
            blocked = (_FORBIDDEN_FUNCTIONS | _BLOCKED_GROWTH | _FORMATTERS
                       | {"range", "generate_series"})
            if name in blocked or name.startswith(("read_", "pragma_", "duckdb_")):
                return None, f"The function {name}() cannot be used in a data change."
        if isinstance(node, (exp.Table, exp.Lateral)) and isinstance(node.this, exp.Func):
            return None, "A function cannot be used as a table in a data change."

    target = tree.this.this if isinstance(tree.this, exp.Schema) else tree.this
    if not isinstance(target, exp.Table):
        return None, _ONE_CHANGE
    for table in _real_tables(tree):
        if (table.catalog or table.db.lower() not in ("", "main")
                or table.name.lower() not in allowed):
            name = ".".join(p.name for p in table.parts)
            return None, _unknown_tables_message({name}, allowed)

    with _PARSER.cursor() as cursor:
        try:
            parsed = cursor.extract_statements(sql)
        except duckdb.Error as error:
            return None, f"The SQL is not valid. {error}"
    if len(parsed) != 1 or parsed[0].type != _EDIT_TYPES[type(tree)]:
        return None, _ONE_CHANGE
    return target.name.lower(), "SQL is valid"


def _json_nodes(value):
    """Every object in a nested JSON value."""
    stack = [value]
    while stack:
        item = stack.pop()
        if isinstance(item, dict):
            yield item
            stack.extend(item.values())
        elif isinstance(item, list):
            stack.extend(item)


def _constant(node: dict):
    """A literal as a number or string. DuckDB 1 and 2 store literals differently."""
    literal = node.get("literal")
    if isinstance(literal, dict):
        value = literal.get("text")
        if literal.get("kind") == "STRING":
            return value
    else:
        value = (node.get("value") or {}).get("value")
        if isinstance(value, str):
            return value
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _growth_problem(call: dict) -> str | None:
    """Explain why a function call could use an unsafe amount of memory."""
    name = call["function_name"].lower()
    if name in _BLOCKED_GROWTH:
        return f"The function {name}() is not available."
    inner = list(_json_nodes(call.get("arguments") or call.get("children") or []))
    constants = [_constant(n) for n in inner if n.get("class") == "CONSTANT"]
    if name in _FORMATTERS:
        if any(isinstance(c, str) and re.search(r"\d{4,}|[*]|\{:?\{", c) for c in constants):
            return f"The width used in {name}() is too large."
    elif name in _CAPPED_GROWTH:
        cap = _CAPPED_GROWTH[name]
        too_big = any(isinstance(c, float) and abs(c) > cap for c in constants)
        computed = any(n.get("function_name") in ("*", "**", "^", "pow", "power", "<<")
                       for n in inner)
        if too_big or computed:
            return f"The size used in {name}() must be a plain number up to {cap:,}."
    return None


def _check_with_duckdb(sql: str, allowed: set[str], expected=frozenset()) -> tuple[bool, str]:
    """Second opinion, from the parser that will actually run the query.

    CTE scope was settled above, so here any CTE name is accepted. `expected`
    holds the tables sqlglot found; DuckDB must find them too.
    """
    with _PARSER.cursor() as cursor:
        try:
            statements = cursor.extract_statements(sql)
            if len(statements) != 1:
                return False, "Only one statement can run at a time."
            if statements[0].type != duckdb.StatementType.SELECT:
                return False, "Only read-only SELECT queries can run here."
            tree = json.loads(cursor.execute(
                "SELECT json_serialize_sql(?::VARCHAR)", [sql]).fetchone()[0])
        except duckdb.Error as error:
            return False, f"The SQL is not valid. {error}"
    if tree.get("error"):
        return False, f"The SQL is not supported here. {tree.get('error_message', '')}".strip()

    nodes = list(_json_nodes(tree))
    ctes = {
        str(entry["key"]).lower()
        for node in nodes if isinstance(node.get("cte_map"), dict)
        for entry in node["cte_map"].get("map", [])
    }
    # As a table, range() produces rows one block at a time, which is safe.
    streamed = {id(n["function"]) for n in nodes if n.get("type") == "TABLE_FUNCTION"}
    unknown, seen = set(), set()
    for node in nodes:
        if node.get("function_name") and id(node) not in streamed:
            if node["function_name"].lower() in _FORBIDDEN_FUNCTIONS:
                return False, f"The function {node['function_name']}() is not available."
            if problem := _growth_problem(node):
                return False, problem
        if node.get("type") == "BASE_TABLE":
            name, schema = node["table_name"].lower(), node.get("schema_name", "").lower()
            seen.add(name)
            if node.get("catalog_name") or schema not in ("", "main"):
                unknown.add(f"{schema}.{name}")
            elif name not in allowed and (schema or name not in ctes):
                unknown.add(name)
        elif node.get("type") == "TABLE_FUNCTION":
            function = node["function"]["function_name"].lower()
            if function not in _SAFE_DUCKDB_TABLE_FUNCTIONS:
                return False, f"The function {function}() cannot be used as a table."
        elif node.get("type") == "SHOW_REF":
            return False, "Only read-only SELECT queries can run here."
    if unknown:
        return False, _unknown_tables_message(unknown, allowed)
    if not expected <= seen:  # e.g. a future DuckDB release changes its tree
        return False, "The query could not be checked safely. Try writing it more simply."
    return True, "SQL is valid"
