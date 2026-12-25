"""Problems found when the finished backend was reviewed, one section each."""

import json
import os
import time
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from main import create_app
from modules import limits
from modules.sessions import MAX_SCHEMA_TEXT


# ---- 1. A huge result must not fill the server's memory ----------------

def test_long_cells_and_large_results_are_cut(settings):
    with TestClient(create_app(replace(settings, max_result_mb=0.1, max_result_rows=5000))) as c:
        headers = {"X-Session-Id": c.post("/sessions").json()["session_id"]}
        sql = ("SELECT r, long FROM (SELECT string_agg(p.product_name, '') AS long "
               "FROM products p, orders), range(3000) t(r)")
        response = c.post("/sql/run", json={"sql": sql}, headers=headers)
    result = response.json()["result"]
    assert len(response.content) < 200_000
    assert result["truncated"] is True and 0 < result["row_count"] < 3000
    assert len(result["rows"][0][1]) == limits.MAX_CELL + 1


def test_one_row_is_always_kept():
    assert limits.fit([["x" * 500], ["y"]], 10) == [["x" * 500]]


def test_stored_answers_are_small(ask, model, session):
    model.add("query", {"sql": "SELECT r, repeat_me FROM (SELECT string_agg(product_name, '') || "
                               "string_agg(description, '') AS repeat_me FROM products, "
                               "categories, orders), range(100) t(r)"})
    ask("x")
    stored = session.get("/history?answers=true").json()["messages"][0]
    assert stored["kind"] == "answer" and len(json.dumps(stored)) < 1_200_000


# ---- 2. A preview must show exactly what happens -----------------------

@pytest.mark.parametrize("sql", [
    "DELETE FROM customers WHERE random() < 0.5",
    "UPDATE customers SET city = uuid()",
    "UPDATE customers SET city = gen_random_uuid()::VARCHAR",
    "UPDATE customers SET city = uuidv7()::VARCHAR",
    "DELETE FROM customers WHERE customer_id IN (SELECT customer_id FROM customers USING SAMPLE 5)",
    "INSERT INTO shippers (shipper_id) SELECT nextval('_querious.edit_order')",
])
def test_random_changes_are_refused(session, sql):
    response = session.post("/edits/preview", json={"sql": sql})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "sql_rejected"


def test_today_can_still_be_used(session):
    sql = "UPDATE orders SET order_date = current_date WHERE order_id = 1"
    assert session.post("/edits/preview", json={"sql": sql}).status_code == 200


# ---- 3. Every route that calls the model counts toward the limit -------

def test_worded_edits_count_toward_the_limit(settings, model):
    model.add("edit", *[{"sql": "UPDATE customers SET city = 'x'", "summary": "s"}] * 5)
    with TestClient(create_app(replace(settings, questions_per_minute=2))) as c:
        headers = {"X-Session-Id": c.post("/sessions").json()["session_id"]}
        codes = [c.post("/edits/preview", json={"request": "x"}, headers=headers).status_code
                 for _ in range(4)]
    assert codes == [200, 200, 429, 429] and model.count("edit") == 2


# ---- 4. Fewer tokens and calls -----------------------------------------

def test_a_question_needs_two_model_calls(ask, model):
    model.add("route", {"route": "question", "request": "x", "sql": "SELECT 1 AS n"})
    answer, steps = ask("x")
    assert answer["result"]["rows"] == [[1]]
    assert [agent for agent, _ in model.calls] == ["route", "insights"]
    assert steps == ["reading_schema", "writing_sql", "checking", "running", "explaining"]


def test_the_query_agent_corrects_the_first_sql(ask, model):
    model.add("route", {"route": "question", "request": "x", "sql": "SELECT nme FROM customers"})
    model.add("query", {"sql": "SELECT 2 AS n"})
    answer, _ = ask("x")
    assert answer["result"]["rows"] == [[2]] and answer["corrections"] == 1
    assert "nme" in model.calls[1][1][-1]["content"]


def test_the_first_reply_can_say_what_is_missing(ask, model):
    model.add("route", {"route": "question", "request": "x", "problem": "There are no invoices."})
    assert ask("x")[0]["error"]["message"] == "There are no invoices."
    assert model.count("query") == 0


def test_sample_schema_is_short(ask, model):
    ask("x")
    assert len(model.calls[0][1][0]["content"]) < 5_000


def test_wide_tables_lose_detail_but_keep_every_column(upload, ask, model):
    names = [f"measurement_number_{i}" for i in range(400)]
    upload("wide.csv", ",".join(names) + "\n" + ",".join(["some value"] * 400) + "\n")
    ask("x")
    prompt = model.calls[0][1][0]["content"]
    assert len(prompt) < MAX_SCHEMA_TEXT + 4_000
    assert all(name in prompt for name in names)


# ---- 5. Uploads --------------------------------------------------------

def test_a_late_odd_value_still_decides_the_type(upload, run):
    """Only the first rows are checked at first, so a late one must not be missed."""
    lines = [str(i) for i in range(5_000)] + ["not a number"]
    upload("late.csv", "n\n" + "\n".join(lines) + "\n")
    result = run("SELECT count(*), max(typeof(n)) FROM late")["result"]["rows"]
    assert result == [[5_001, "VARCHAR"]]


# ---- 6. One visitor cannot take every session --------------------------

def test_sessions_per_visitor(settings):
    limited = replace(settings, sessions_per_hour=2, client_ip_header="X-Real-IP")
    with TestClient(create_app(limited)) as c:
        def start(address):
            return c.post("/sessions", headers={"X-Real-IP": address}).status_code
        assert [start("203.0.113.5") for _ in range(3)] == [201, 201, 429]
        assert start("203.0.113.6") == 201
        # One IPv6 visitor usually has a whole /64 block of addresses.
        assert [start(f"2001:db8::{i}") for i in range(3)] == [201, 201, 429]
        assert [start("127.0.0.1") for _ in range(3)] == [201, 201, 201]


def test_the_header_is_ignored_unless_configured(settings):
    with TestClient(create_app(replace(settings, sessions_per_hour=1))) as c:
        codes = [c.post("/sessions", headers={"X-Real-IP": f"203.0.113.{i}"}).status_code
                 for i in range(2)]
    assert codes == [201, 429]


def test_a_full_server_removes_unused_sessions_only(settings):
    with TestClient(create_app(replace(settings, max_sessions=2))) as c:
        used, unused = [c.post("/sessions").json()["session_id"] for _ in range(2)]
        c.post("/datasets", files={"file": ("a.csv", b"n\n1\n")}, headers={"X-Session-Id": used})
        assert c.post("/sessions").status_code == 503  # both are too recent to remove
        old = time.time() - 3600
        for folder in (settings.data_dir / "sessions").iterdir():
            os.utime(folder, (old, old))
        assert c.post("/sessions").status_code == 201
        assert c.get("/datasets", headers={"X-Session-Id": used}).status_code == 200
        assert c.get("/datasets", headers={"X-Session-Id": unused}).status_code == 404


# ---- 7. Times ----------------------------------------------------------

def test_times_carry_their_zone(ask, model, session):
    model.add("route", {"route": "chat", "reply": "hi"})
    ask("hi")
    for text in (session.get("/history").json()["history"][0]["created_at"],
                 session.get("/datasets").json()["datasets"][0]["created_at"]):
        when = datetime.fromisoformat(text)
        assert when.utcoffset() == timedelta(0)
        assert abs(datetime.now(timezone.utc) - when) < timedelta(minutes=1)
