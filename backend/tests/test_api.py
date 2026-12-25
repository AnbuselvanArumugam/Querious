import re
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from main import create_app
from modules.config import BACKEND_DIR, Settings
from modules.suggestions import NORTHWIND_QUESTIONS

# One correct query per suggested question, to prove the sample can answer it.
ANSWERS = {
    NORTHWIND_QUESTIONS[0]: "SELECT country, count(*) n FROM customers GROUP BY 1 ORDER BY n DESC LIMIT 1",
    NORTHWIND_QUESTIONS[1]: "SELECT product_name, unit_price FROM products ORDER BY 2 DESC LIMIT 5",
    NORTHWIND_QUESTIONS[2]: "SELECT category_name, sum(quantity) FROM order_details JOIN products "
                            "USING (product_id) JOIN categories USING (category_id) GROUP BY 1",
    NORTHWIND_QUESTIONS[3]: "SELECT first_name, last_name FROM employees WHERE city = 'London'",
    NORTHWIND_QUESTIONS[4]: "SELECT company_name, sum(freight) FROM orders JOIN shippers "
                            "USING (shipper_id) GROUP BY 1",
    NORTHWIND_QUESTIONS[5]: "SELECT product_name, unit_price FROM products WHERE discontinued",
}


# ---- sessions ----------------------------------------------------------

def test_new_session_has_the_full_sample(session):
    tables = session.get("/schema").json()["tables"]
    assert {t["name"]: t["row_count"] for t in tables} == {
        "categories": 8, "suppliers": 10, "customers": 30, "employees": 9, "shippers": 3,
        "products": 30, "orders": 25, "order_details": 48}
    assert all(t["columns"] and len(t["sample_rows"]) in (3, 5) for t in tables)


def test_sample_matches_the_original_mysql_seed(run):
    seed = (BACKEND_DIR / "sample_data" / "northwind_mysql.sql").read_text(encoding="utf-8")
    rows = re.search(r"INSERT INTO products .*?VALUES(.*?);\n", seed, re.S).group(1)
    prices = [float(p) for p in re.findall(r",\d+,\d+,(\d+\.\d\d),", rows)]
    assert run("SELECT sum(unit_price), count(*) FROM products")["result"]["rows"] == [
        [pytest.approx(sum(prices)), len(prices)]]


def test_every_suggested_question_can_be_answered(session, run):
    questions = session.get("/schema").json()["suggested_questions"]
    assert questions == NORTHWIND_QUESTIONS
    for question in questions:
        assert run(ANSWERS[question])["result"]["row_count"] > 0, question


@pytest.mark.parametrize("session_id, status", [
    (None, 401), ("nope", 404), ("../../etc", 404), ("a" * 43, 404), (".", 404)])
def test_missing_or_unknown_session(client, session_id, status):
    headers = {"X-Session-Id": session_id} if session_id else {}
    response = client.get("/datasets", headers=headers)
    assert response.status_code == status
    assert response.json()["error"]["next_step"]


def test_sessions_cannot_see_each_other(session, upload):
    upload("mine.csv", "a\n1\n")
    other = session.post("/sessions").json()["session_id"]
    response = session.post("/sql/run", json={"sql": "SELECT * FROM mine"},
                            headers={"X-Session-Id": other})
    assert response.status_code == 422


def test_session_survives_a_restart(settings):
    with TestClient(create_app(settings)) as first:
        headers = {"X-Session-Id": first.post("/sessions").json()["session_id"]}
        first.post("/datasets", files={"file": ("kept.csv", b"a\n7\n")}, headers=headers)
    with TestClient(create_app(settings)) as second:
        result = second.post("/sql/run", json={"sql": "SELECT * FROM kept"}, headers=headers)
        assert result.json()["result"]["rows"] == [[7]]


def test_expired_sessions_are_deleted(settings):
    with TestClient(create_app(replace(settings, session_ttl_hours=1e-9))) as client:
        old = client.post("/sessions").json()["session_id"]
        client.post("/sessions")
        assert client.get("/datasets", headers={"X-Session-Id": old}).status_code == 404


def test_session_limit(settings):
    with TestClient(create_app(replace(settings, max_sessions=1))) as client:
        assert client.post("/sessions").status_code == 201
        assert client.post("/sessions").json()["error"]["code"] == "server_full"


# ---- datasets ----------------------------------------------------------

def test_upload_never_replaces_an_existing_table(upload, run):
    result = upload("customers.csv", "id,name\n1,Mine\n")
    assert result["tables"] == [{"name": "customers_2", "row_count": 1}]
    assert "already exists" in result["warnings"][0]
    assert run("SELECT count(*) FROM customers")["result"]["rows"] == [[30]]


def test_question_can_join_two_uploads(upload, run):
    upload("people.csv", "id,name\n1,Asha\n2,Ravi\n")
    upload("sales.csv", "person_id,amount\n1,10\n1,5\n2,7\n")
    assert run("SELECT name, sum(amount) FROM people JOIN sales ON id = person_id "
               "GROUP BY 1 ORDER BY 1")["result"]["rows"] == [["Asha", 15], ["Ravi", 7]]


def test_inactive_datasets_cannot_be_queried(session, upload, run):
    dataset = upload("extra.csv", "a\n1\n")
    path = f"/datasets/{dataset['id']}"
    assert session.patch(path, json={"active": False}).json()["active"] is False
    run("SELECT * FROM extra", 422)
    assert "extra" not in [t["name"] for t in session.get("/schema").json()["tables"]]
    session.patch(path, json={"active": True})
    run("SELECT * FROM extra")


def test_remove_dataset(session, upload, run, settings):
    dataset = upload("gone.csv", "a\n1\n")
    assert list(settings.data_dir.rglob(f"{dataset['id']}.csv"))
    left = session.delete(f"/datasets/{dataset['id']}").json()["datasets"]
    assert [d["name"] for d in left] == ["Northwind sample"]
    assert not list(settings.data_dir.rglob(f"{dataset['id']}.csv"))
    run("SELECT * FROM gone", 422)
    assert session.delete(f"/datasets/{dataset['id']}").status_code == 404


def test_original_file_is_kept_unchanged(upload, settings):
    content = b"a, b\r\n 1,x\r\n"
    dataset = upload("raw.csv", content)
    assert next(settings.data_dir.rglob(f"{dataset['id']}.csv")).read_bytes() == content


@pytest.mark.parametrize("name", [
    "../../evil.csv", "..\\..\\evil.csv", "/etc/cron.d/evil.csv", "C:\\temp\\evil.csv"])
def test_file_names_cannot_escape_the_upload_folder(upload, settings, name):
    dataset = upload(name, "a\n1\n")
    assert dataset["name"] == "evil.csv" and dataset["tables"][0]["name"] == "evil"
    outside = [p for p in settings.data_dir.parent.rglob("*evil*")]
    assert outside == []
    assert len(list(settings.data_dir.rglob("uploads/*.csv"))) == 1


def test_dataset_limit(settings):
    with TestClient(create_app(replace(settings, max_datasets=1))) as client:
        headers = {"X-Session-Id": client.post("/sessions").json()["session_id"]}
        response = client.post("/datasets", files={"file": ("a.csv", b"a\n1\n")}, headers=headers)
        assert response.status_code == 409
        assert not list(settings.data_dir.rglob("uploads/*.csv"))


# ---- running SQL -------------------------------------------------------

@pytest.mark.parametrize("sql", [
    "DROP TABLE customers", "DELETE FROM customers", "SELECT * FROM customers, sqlite_master",
    "SELECT * FROM read_csv('/etc/passwd')", "SELECT * FROM _querious.datasets", "SELECT 1; SELECT 2"])
def test_bad_sql_is_rejected_and_changes_nothing(run, sql):
    assert run(sql, 422)["error"]["code"] == "sql_rejected"
    assert run("SELECT count(*) FROM customers")["result"]["rows"] == [[30]]


@pytest.mark.parametrize("sql", [
    "DROP TABLE customers", "DELETE FROM customers", "INSERT INTO shippers VALUES (9, 'x', 'y')",
    "SELECT * FROM read_csv('/etc/passwd')", "COPY customers TO '/tmp/querious_leak.csv'",
    "SET enable_external_access = true", "INSTALL httpfs"])
def test_the_database_itself_refuses_even_without_the_validator(run, monkeypatch, sql):
    monkeypatch.setattr("modules.sessions.validate_sql", lambda *_: (True, ""))
    assert run(sql, 422)["error"]["code"] == "sql_failed"
    assert run("SELECT count(*) FROM customers")["result"]["rows"] == [[30]]


def test_failed_query_returns_an_error_not_a_crash(run):
    error = run("SELECT nope FROM customers", 422)["error"]
    assert error["code"] == "sql_failed" and "nope" in error["message"]


def test_slow_queries_are_stopped(run):
    slow = "SELECT count(*) FROM generate_series(1, 1000000) a, generate_series(1, 1000000) b WHERE a <> b"
    assert run(slow, 408)["error"]["code"] == "query_timeout"
    run("SELECT 1")  # the session still works


def test_long_results_are_cut_and_say_so(run):
    result = run("SELECT * FROM generate_series(1, 500)")["result"]
    assert result["row_count"] == 100 and result["truncated"] is True


def test_values_are_json_safe(run):
    row = run("SELECT 1.25::DECIMAL(5,2), 'nan'::DOUBLE, DATE '2026-12-23', NULL, [1, 2], "
              "{'a': 1}, 'x'::BLOB, INTERVAL 1 DAY")["result"]["rows"][0]
    assert row[:6] == [1.25, None, "2026-12-23", None, [1, 2], {"a": 1}]


# ---- server ------------------------------------------------------------

def test_shutdown_route_is_gone(client):
    for path in ("/shutdown", "/api/shutdown"):
        assert client.post(path).status_code == 404


def test_cors_only_allows_listed_origins(client):
    def allowed(origin):
        response = client.get("/health", headers={"Origin": origin})
        return response.headers.get("access-control-allow-origin")
    assert allowed("http://localhost:5173") == "http://localhost:5173"
    assert allowed("https://evil.example") is None


def test_wildcard_origin_is_refused(monkeypatch):
    monkeypatch.setenv("ALLOWED_ORIGINS", "*")
    with pytest.raises(ValueError, match="exact origins"):
        Settings.from_env()


def test_crashes_become_clear_errors_the_browser_can_read(session, monkeypatch):
    monkeypatch.setattr("modules.sessions.Session.datasets", lambda self: 1 / 0)
    response = session.get("/datasets", headers={"Origin": "http://localhost:5173"})
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "server_error"
    assert "ZeroDivision" not in response.text
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_health_reports_what_is_really_connected(client):
    body = client.get("/health").json()
    assert body["status"] == "degraded"  # no AI key in tests
    assert body["database"]["connected"] is True
    assert body["mysql"] == {"configured": False, "connected": None,
                             "detail": "Not configured. New sessions use the Northwind sample."}
    assert body["llm"]["configured"] is False and body["llm"]["connected"] is False


def test_requests_with_missing_fields_use_the_same_error_shape(session):
    response = session.post("/sql/run", json={})
    assert response.status_code == 422 and "sql" in response.json()["error"]["message"]
