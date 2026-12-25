"""MySQL as a read-only source.

The first tests need no server. The rest need a real one and are skipped
unless TEST_MYSQL_HOST is set. They create and drop a database called
querious_test, so point them at a throwaway server.
"""

import os
from dataclasses import replace

import mysql.connector
import pytest
from fastapi.testclient import TestClient

from main import create_app
from modules import cache
from modules.config import BACKEND_DIR, MySQLSettings


def test_unreachable_mysql_falls_back_to_the_sample_and_says_so(settings):
    cache.clear()
    down = MySQLSettings("127.0.0.1", 1, "u", "hunter2", "shop")
    with TestClient(create_app(replace(settings, mysql=down))) as client:
        created = client.post("/sessions").json()
        assert created["datasets"][0]["source"] == "sample"
        assert "Northwind sample was loaded instead" in created["warnings"][0]
        health = client.get("/health")
        assert health.json()["status"] == "degraded"
        assert health.json()["mysql"]["connected"] is False
        assert "hunter2" not in health.text + str(created)


HOST = os.getenv("TEST_MYSQL_HOST")
needs_mysql = pytest.mark.skipif(not HOST, reason="TEST_MYSQL_HOST is not set")
DATABASE = "querious_test"


@pytest.fixture
def server():
    admin = {"host": HOST, "port": int(os.getenv("TEST_MYSQL_PORT", "3306")),
             "user": os.getenv("TEST_MYSQL_USER", "root"),
             "password": os.getenv("TEST_MYSQL_PASSWORD", "")}
    connection = mysql.connector.connect(**admin, autocommit=True, use_pure=True)
    cursor = connection.cursor()

    def execute(sql):
        cursor.execute(sql)
        return cursor.fetchall() if cursor.description else None

    execute(f"DROP DATABASE IF EXISTS {DATABASE}")
    execute(f"CREATE DATABASE {DATABASE} CHARACTER SET utf8mb4")
    execute(f"USE {DATABASE}")
    seed = (BACKEND_DIR / "sample_data" / "northwind_mysql.sql").read_text(encoding="utf-8")
    seed = "\n".join(x for x in seed.splitlines() if not x.startswith(("--", "USE ", "SELECT ")))
    for statement in seed.split(";\n"):
        if statement.strip():
            execute(statement)
    execute("CREATE TABLE `Odd Types` (`Order` INT, big BIGINT UNSIGNED, d DECIMAL(10,2), t TIME, "
            "s SET('a','b'), e ENUM('x','y'), b BIT(1), j TEXT, img BLOB, y YEAR)")
    execute("INSERT INTO `Odd Types` VALUES (1, 18446744073709551615, 1.25, '10:00:00', 'a,b', "
            "'x', b'1', 'é', 'zz', 2026), (NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL)")
    execute("DROP USER IF EXISTS 'querious_reader'@'%'")
    execute("CREATE USER 'querious_reader'@'%' IDENTIFIED BY 'reader-pw'")
    execute(f"GRANT SELECT ON {DATABASE}.* TO 'querious_reader'@'%'")
    yield admin, execute
    execute(f"DROP DATABASE {DATABASE}")
    execute("DROP USER 'querious_reader'@'%'")
    connection.close()


def snapshot(execute):
    tables = [r[0] for r in execute("SHOW TABLES")]
    return {t: execute(f"CHECKSUM TABLE `{t}`")[0][1] for t in tables}


@needs_mysql
def test_uploads_and_queries_cannot_affect_mysql(server, settings):
    admin, execute = server
    before = snapshot(execute)
    # Use the account that CAN write, to show the app never tries to.
    source = MySQLSettings(admin["host"], admin["port"], admin["user"], admin["password"], DATABASE)
    with TestClient(create_app(replace(settings, mysql=source))) as client:
        created = client.post("/sessions").json()
        assert created["datasets"][0]["source"] == "mysql"
        assert "can change data" in created["warnings"][0]
        client.headers["X-Session-Id"] = created["session_id"]
        for name in ("customers.csv", "orders.csv"):
            assert client.post("/datasets", files={"file": (name, b"id\n1\n")}).status_code == 201
        for sql in ("DROP TABLE customers", "DELETE FROM orders"):
            assert client.post("/sql/run", json={"sql": sql}).status_code == 422
        client.delete(f"/datasets/{created['datasets'][0]['id']}")
    assert snapshot(execute) == before


@needs_mysql
def test_read_only_user_copies_every_table_and_type(server, settings):
    admin, _ = server
    cache.clear()
    source = MySQLSettings(admin["host"], admin["port"], "querious_reader", "reader-pw", DATABASE)
    with TestClient(create_app(replace(settings, mysql=source))) as client:
        created = client.post("/sessions").json()
        assert created["warnings"] == []
        assert len(created["datasets"][0]["tables"]) == 9
        client.headers["X-Session-Id"] = created["session_id"]
        result = client.post("/sql/run", json={"sql": "SELECT * FROM odd_types"}).json()["result"]
        assert [c["name"] for c in result["columns"]] == [
            "order_value", "big", "d", "t", "s", "e", "b", "j", "y"]
        assert result["rows"][0] == [
            1, 18446744073709551615, 1.25, "10:00:00", "a,b", "x", 1, "é", 2026]
        assert result["rows"][1] == [None] * 9
        total = client.post("/sql/run", json={"sql": "SELECT sum(freight) FROM orders"}).json()
        assert total["result"]["rows"][0][0] > 0
        assert client.get("/health").json()["mysql"]["connected"] is True


@needs_mysql
def test_row_limit_is_applied_and_reported(server, settings):
    admin, _ = server
    source = MySQLSettings(admin["host"], admin["port"], "querious_reader", "reader-pw", DATABASE)
    with TestClient(create_app(replace(settings, mysql=source, max_rows_per_table=20))) as client:
        created = client.post("/sessions").json()
        rows = {t["name"]: t["row_count"] for t in created["datasets"][0]["tables"]}
        assert rows["customers"] == 20
        assert "Only the first 20 rows of customers were copied." in created["warnings"]
