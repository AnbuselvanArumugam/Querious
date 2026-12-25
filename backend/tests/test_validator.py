import pytest

from modules.validator import extract_referenced_tables, validate_sql

TABLES = ["customers", "orders"]


def check(sql):
    return validate_sql(sql, TABLES)


@pytest.mark.parametrize("sql", [
    "SELECT * FROM customers",
    'SELECT * FROM "customers";',
    "select * from CUSTOMERS",
    "SELECT * FROM main.customers",
    "FROM customers",
    "SELECT 1",
    "SELECT c.name FROM customers c JOIN orders o ON c.id = o.customer_id",
    'SELECT * FROM main.customers AS "c d" JOIN orders USING (id)',
    "SELECT * FROM customers, orders",
    "SELECT * FROM customers UNION ALL SELECT * FROM orders",
    "SELECT updated_at FROM customers",
    "SELECT * FROM generate_series(1, 3)",
    "SELECT * FROM customers -- ; DROP TABLE customers",
    # These were rejected by the old keyword list.
    "SELECT REPLACE(name, 'a', 'b') FROM customers",
    "SELECT * FROM customers WHERE name = 'Create Co'",
    "SELECT * FROM customers WHERE note = 'DROP TABLE x; DELETE'",
    'SELECT "update" FROM customers',
    # WITH, including nested, chained and recursive forms.
    "WITH big AS (SELECT * FROM orders) SELECT * FROM big",
    "WITH a AS (SELECT * FROM orders), b AS (SELECT * FROM a) SELECT * FROM b, customers",
    "WITH a AS (SELECT 1 AS x) SELECT * FROM (SELECT * FROM a) t",
    "WITH RECURSIVE r AS (SELECT 1 AS n UNION ALL SELECT n + 1 FROM r WHERE n < 5) SELECT * FROM r",
])
def test_read_only_queries_pass(sql):
    valid, message = check(sql)
    assert valid, message


@pytest.mark.parametrize("sql", [
    "", "   ", "-- nothing here", "hello there", "SELECT FROM WHERE",
    "DROP TABLE customers",
    "DELETE FROM customers",
    "UPDATE customers SET name = 'x'",
    "INSERT INTO customers VALUES (1)",
    "CREATE TABLE x AS SELECT * FROM customers",
    "ALTER TABLE customers ADD COLUMN x INT",
    "TRUNCATE customers",
    "MERGE INTO customers USING orders ON true WHEN MATCHED THEN DELETE",
    "SELECT * FROM customers; DROP TABLE customers",
    "SELECT * FROM customers; SELECT * FROM orders",
    "WITH x AS (DELETE FROM customers RETURNING *) SELECT * FROM x",
    "SELECT * INTO copy FROM customers",
    "COPY customers TO '/tmp/out.csv'",
    "ATTACH 'other.db'", "PRAGMA database_list", "SET memory_limit = '10GB'",
    "INSTALL httpfs", "LOAD httpfs", "CALL pragma_version()", "EXPLAIN ANALYZE SELECT 1",
    "DESCRIBE customers", "SHOW TABLES", "BEGIN", "EXPORT DATABASE 'x'",
    "SELECT * FROM (SHOW TABLES)", "SELECT * FROM (DESCRIBE secret)",
])
def test_everything_else_is_rejected(sql):
    assert check(sql)[0] is False


@pytest.mark.parametrize("sql", [
    "SELECT * FROM secret",
    "SELECT * FROM customers, secret",
    "SELECT * FROM customers, sqlite_master",
    "SELECT * FROM customers WHERE id IN (SELECT id FROM secret)",
    "SELECT (SELECT max(id) FROM secret) FROM customers",
    "SELECT * FROM customers UNION SELECT * FROM secret",
    "SELECT * FROM customers, LATERAL (SELECT * FROM secret) s",
    "WITH a AS (SELECT * FROM secret) SELECT * FROM a",
    "SELECT * FROM _querious.datasets",
    "SELECT * FROM information_schema.tables",
    "SELECT * FROM other.main.customers",
    # A CTE name must not excuse the same name outside its scope.
    "SELECT * FROM (WITH secret AS (SELECT 1) SELECT * FROM secret) t, secret",
    "SELECT * FROM (WITH sqlite_master AS (SELECT 1) SELECT * FROM sqlite_master) t, sqlite_master",
    "WITH secret AS (SELECT * FROM secret) SELECT * FROM secret",
    "WITH a AS (SELECT * FROM duckdb_logs), duckdb_logs AS (SELECT 1) SELECT * FROM a",
])
def test_tables_outside_the_active_datasets_are_rejected(sql):
    valid, message = check(sql)
    assert valid is False
    assert "not found in the active datasets" in message


@pytest.mark.parametrize("sql", [
    "SELECT * FROM read_csv('/etc/passwd')",
    "SELECT * FROM read_text('/etc/passwd')",
    "SELECT * FROM '/etc/passwd'",
    "SELECT * FROM 'https://example.com/x.parquet'",
    "SELECT * FROM glob('/*')",
    "SELECT * FROM customers, read_blob('/etc/passwd')",
    "SELECT * FROM customers, LATERAL read_csv('/etc/passwd')",
    "SELECT * FROM query('SELECT * FROM secret')",
    "SELECT * FROM query_table('secret')",
    "SELECT * FROM duckdb_settings()",
    "SELECT current_setting('temp_directory')",
])
def test_files_network_and_settings_are_out_of_reach(sql):
    assert check(sql)[0] is False


def test_duckdb_check_works_on_its_own():
    """The second parser must refuse these even if the first one missed them."""
    from modules.validator import _check_with_duckdb
    for sql in ("SELECT * FROM secret", "SELECT * FROM customers, sqlite_master",
                "SELECT * FROM _querious.datasets", "SELECT * FROM read_csv('x')",
                "SELECT * FROM (SHOW TABLES)", "DROP TABLE customers", "SELECT 1; SELECT 2"):
        assert _check_with_duckdb(sql, {"customers"})[0] is False, sql


@pytest.mark.parametrize("sql", [
    "SELECT repeat('x', 2000000000)",
    "SELECT lpad('x', 1000000000, 'y')",
    "SELECT rpad('x', 1000000000, 'y')",
    "SELECT range(1000000000)",
    "SELECT range(1000 * 1000000)",
    "SELECT length(generate_series(1, 500000000))",
    "SELECT * FROM unnest(range(1000000000))",
    "SELECT list_resize([1], 1000000000)",
    "SELECT array_resize([1], 1000000000)",
    "SELECT format('{:>1000000000}', 'x')",
    "SELECT printf('%1000000000d', 1)",
    "SELECT printf('%*d', 1000000000, 1)",
])
def test_queries_that_could_exhaust_memory_are_rejected(sql):
    assert check(sql)[0] is False


@pytest.mark.parametrize("sql", [
    "SELECT lpad(name, 10, '0') FROM customers",
    "SELECT printf('%.2f', 1.5), format('{:.1f}', 2.5)",
    "SELECT * FROM range(100000000) LIMIT 5",
    "SELECT unnest(generate_series(DATE '2026-01-01', DATE '2026-12-31', INTERVAL 1 DAY))",
])
def test_normal_uses_of_those_functions_still_work(sql):
    assert check(sql) == (True, "SQL is valid")


def test_query_is_refused_when_the_two_parsers_disagree():
    from modules.validator import _check_with_duckdb
    assert _check_with_duckdb("SELECT 1", {"customers"}, {"customers"})[0] is False


def test_no_active_tables_rejects_every_table():
    assert validate_sql("SELECT * FROM customers", [])[0] is False


def test_messages_name_the_problem():
    assert "secret" in check("SELECT * FROM secret")[1]
    assert "customers, orders" in check("SELECT * FROM secret")[1]
    assert "one statement" in check("SELECT 1; SELECT 2")[1]
    assert "DROP" in check("DROP TABLE customers")[1]


def test_extract_referenced_tables_ignores_ctes():
    sql = "WITH big AS (SELECT * FROM orders) SELECT * FROM big, customers"
    assert extract_referenced_tables(sql) == {"orders", "customers"}
