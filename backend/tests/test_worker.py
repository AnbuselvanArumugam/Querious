"""Sessions in their own processes, as they run in production."""

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from main import create_app


@pytest.fixture
def server(settings):
    settings = replace(settings, isolate_sessions=True, max_awake_sessions=1,
                       query_timeout_seconds=5, worker_memory_mb=700)
    with TestClient(create_app(settings)) as client:
        yield client


def start(server):
    return {"X-Session-Id": server.post("/sessions").json()["session_id"]}


def query(server, headers, sql):
    return server.post("/sql/run", json={"sql": sql}, headers=headers)


def test_uploads_queries_and_errors_work_across_the_process(server):
    headers = start(server)
    made = server.post("/datasets", files={"file": ("a.csv", b"n\n1\n2\n")}, headers=headers)
    assert made.status_code == 201
    assert query(server, headers, "SELECT sum(n) FROM a").json()["result"]["rows"] == [[3]]
    error = query(server, headers, "SELECT x FROM a")
    assert error.status_code == 422 and error.json()["error"]["code"] == "sql_failed"
    assert server.get("/export?table=a", headers=headers).content.endswith(b"1\r\n2\r\n")


def test_a_query_that_eats_memory_cannot_take_the_server_down(server):
    first, second = start(server), start(server)
    # A valid query that gets past both the validator and DuckDB's memory limit.
    grow = ("SELECT s" + "||s" * 300 + " AS x FROM (SELECT string_agg(description, '') AS s "
            "FROM categories, orders, orders o2, products)")
    response = query(server, first, grow)
    assert response.status_code == 422
    assert "more memory than a session may use" in response.json()["error"]["message"]
    assert not server.app.state.store.get(first["X-Session-Id"]).awake  # it was stopped
    assert query(server, first, "SELECT count(*) FROM orders").json()["result"]["rows"] == [[25]]
    assert query(server, second, "SELECT 1").status_code == 200


def test_a_killed_process_is_restarted_with_its_data(server):
    headers = start(server)
    server.post("/datasets", files={"file": ("a.csv", b"n\n1\n")}, headers=headers)
    server.app.state.store.get(headers["X-Session-Id"])._process.kill()
    responses = [query(server, headers, "SELECT * FROM a") for _ in range(2)]
    assert responses[-1].json()["result"]["rows"] == [[1]]


def test_only_a_few_sessions_stay_awake(server):
    first, second = start(server), start(server)
    store = server.app.state.store
    awake = [s.id for s in store._open.values() if s.awake]
    assert awake == [second["X-Session-Id"]]
    assert query(server, first, "SELECT 1").status_code == 200  # wakes up again
