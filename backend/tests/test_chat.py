import threading
import time

import groq
import httpx
import pytest

from modules import llm
from modules.config import Settings
from modules.errors import AppError

BY_COUNTRY = "SELECT country, count(*) AS customers FROM customers GROUP BY 1 ORDER BY 2 DESC, 1"


def test_a_question_gets_a_full_answer(ask, model):
    model.add("query", {"sql": BY_COUNTRY})
    model.add("insights", {
        "heading": "Customers by country", "headline": "4 customers",
        "explanation": "USA has the most customers.", "follow_ups": ["A?", "B?", "C?", "D?"]})
    answer, steps = ask("Customers per country?")
    assert steps == ["reading_schema", "writing_sql", "checking", "running", "explaining"]
    assert answer["kind"] == "answer" and answer["heading"] == "Customers by country"
    assert answer["sql"] == BY_COUNTRY and answer["result"]["row_count"] > 3
    assert answer["chart"]["type"] == "bar"
    assert answer["follow_ups"] == ["A?", "B?", "C?"]


def test_a_follow_up_sees_the_previous_question_and_sql(ask, model):
    model.add("query", {"sql": BY_COUNTRY}, {"sql": BY_COUNTRY + " LIMIT 3"})
    ask("Customers per country?")
    model.add("route", {"route": "question", "request": "Top 3 countries by customers"})
    answer, _ = ask("now only the top 3")
    assert answer["result"]["row_count"] == 3
    for agent in ("route", "query"):
        sent = str([m for name, m in model.calls if name == agent][-1])
        assert "Customers per country?" in sent and "GROUP BY 1" in sent
    assert "Top 3 countries by customers" in str(model.calls[-2])


def test_model_is_told_about_tables_values_and_row_counts(ask, model):
    model.add("query", {"sql": "SELECT 1"})
    ask("x")
    prompt = model.calls[0][1][0]["content"]
    assert "employees (9 rows, from Northwind sample):" in prompt
    assert "city VARCHAR [all: " in prompt and "London" in prompt


# ---- corrections -------------------------------------------------------

def test_a_failed_query_is_corrected_from_the_error(ask, model):
    model.add("query", {"sql": "SELECT nme FROM customers"}, {"sql": "SELECT 1 AS n"})
    answer, steps = ask("x")
    assert answer["kind"] == "answer" and answer["corrections"] == 1
    assert steps.count("writing_sql") == 2
    assert "nme" in model.calls[2][1][-1]["content"] and "Error:" in model.calls[2][1][-1]["content"]


def test_three_corrections_at_most_then_a_clear_error(ask, model):
    model.add("query", *[{"sql": f"SELECT bad{i} FROM customers"} for i in range(9)])
    answer, _ = ask("x")
    assert model.count("query") == 4  # the first try and three corrections
    assert answer["kind"] == "error" and answer["error"]["code"] == "no_working_sql"
    assert "bad3" in answer["error"]["message"] and answer["sql"] == "SELECT bad3 FROM customers"


def test_a_correction_that_also_fails_when_run_does_not_crash(ask, model):
    """The old pipeline raised KeyError: 'columns' here."""
    model.add("query", {"sql": "SELECT a FROM customers"}, {"sql": "SELECT b FROM customers"},
              {"sql": "SELECT 7 AS n"})
    assert ask("x")[0]["result"]["rows"] == [[7]]


@pytest.mark.parametrize("sql", ["DROP TABLE customers", "DELETE FROM customers",
                                 "SELECT * FROM _querious.messages"])
def test_the_model_cannot_change_data_through_a_question(ask, model, run, sql):
    model.add("query", *[{"sql": sql}] * 4)
    assert ask("x")[0]["kind"] == "error"
    assert run("SELECT count(*) FROM customers")["result"]["rows"] == [[30]]


def test_missing_data_is_explained(ask, model):
    model.add("query", {"sql": "", "problem": "There is no invoices table."})
    answer, _ = ask("Show invoices")
    assert answer["error"]["message"] == "There is no invoices table."


def test_no_active_dataset(ask, model, session):
    dataset = session.get("/datasets").json()["datasets"][0]
    session.patch(f"/datasets/{dataset['id']}", json={"active": False})
    assert ask("x")[0]["error"]["code"] == "no_active_data"
    assert model.calls == []


# ---- conversation and explanations -------------------------------------

def test_ordinary_conversation(ask, model):
    model.add("route", {"route": "chat", "reply": "Hello! Ask me about your data."})
    answer, steps = ask("hi")
    assert answer["kind"] == "message" and answer["text"].startswith("Hello")
    assert model.count("query") == 0 and steps == ["reading_schema"]


def test_a_failed_explanation_keeps_the_answer(ask, model):
    model.add("query", {"sql": BY_COUNTRY})
    model.add("insights", AppError("llm_busy", "busy", "wait"))
    answer, _ = ask("Customers per country?")
    assert answer["kind"] == "answer" and "has the highest customers" in answer["explanation"]
    assert len(answer["follow_ups"]) == 3


def test_made_up_figures_are_replaced(ask, model):
    model.add("query", {"sql": "SELECT count(*) AS customers FROM customers"})
    model.add("insights", {"heading": "Customers", "headline": "4,512",
                           "explanation": "You have 4,512 customers.", "follow_ups": []})
    answer, _ = ask("How many customers?")
    assert answer["headline"] == "30" and "30" in answer["explanation"]
    assert answer["heading"] == "Customers"


def test_results_without_rows(ask, model):
    model.add("query", {"sql": "SELECT * FROM customers WHERE city = 'Atlantis'"})
    answer, _ = ask("x")
    assert answer["headline"] == "No rows" and model.count("insights") == 0


# ---- streams -----------------------------------------------------------

def test_the_same_request_never_runs_twice(ask, model):
    model.add("query", {"sql": "SELECT 1 AS n"})
    first, _ = ask("x", "request-0001")
    second, _ = ask("x", "request-0001")
    assert first == second and model.count("query") == 1


def test_a_stored_answer_is_returned_after_the_job_is_forgotten(settings, model):
    from fastapi.testclient import TestClient

    from main import create_app
    model.add("query", {"sql": "SELECT 1 AS n"})
    body = {"question": "x", "request_id": "request-0002"}
    with TestClient(create_app(settings)) as client:
        headers = {"X-Session-Id": client.post("/sessions").json()["session_id"]}
        client.post("/chat", json=body, headers=headers)
    with TestClient(create_app(settings)) as client:  # a restarted server
        text = client.post("/chat", json=body, headers=headers).text
    assert "event: result" in text and model.count("query") == 1


def test_a_dropped_stream_can_be_rejoined_while_running(session, monkeypatch, model):
    gate = threading.Event()
    real = model.__call__

    def slow(messages, settings, quick=False):
        gate.wait(5)
        return real(messages, settings, quick)
    monkeypatch.setattr("modules.llm.complete", slow)
    model.add("query", {"sql": "SELECT 1 AS n"})
    body, replies = {"question": "x", "request_id": "request-0003"}, []
    threads = [threading.Thread(target=lambda: replies.append(
        session.post("/chat", json=body).text)) for _ in range(2)]
    for thread in threads:
        thread.start()
    time.sleep(0.3)
    gate.set()
    for thread in threads:
        thread.join()
    assert len(replies) == 2 and replies[0] == replies[1]
    assert model.count("query") == 1


def test_keep_alive_is_sent_while_waiting(session, monkeypatch, model):
    monkeypatch.setattr("main.KEEP_ALIVE_SECONDS", 0.1)

    def slow(messages, settings, quick=False):
        time.sleep(0.4)
        return '{"route": "chat", "reply": "hi"}'
    monkeypatch.setattr("modules.llm.complete", slow)
    text = session.post("/chat", json={"question": "x", "request_id": "request-0004"}).text
    assert ": keep-alive" in text and "event: result" in text


def test_question_limits(settings, model):
    from dataclasses import replace

    from fastapi.testclient import TestClient

    from main import create_app
    model.add("route", *[{"route": "chat", "reply": "hi"}] * 3)
    with TestClient(create_app(replace(settings, questions_per_minute=1))) as client:
        headers = {"X-Session-Id": client.post("/sessions").json()["session_id"]}
        texts = [client.post("/chat", headers=headers, json={
            "question": "x", "request_id": f"request-1{i}"}).text for i in range(2)]
    assert '"text": "hi"' in texts[0] and "too_many_questions" in texts[1]


# ---- the model connection ----------------------------------------------

def _respond(monkeypatch, status, body):
    transport = httpx.MockTransport(lambda _: httpx.Response(status, json=body))
    monkeypatch.setattr(llm, "_client", lambda *_a, **_k: groq.Groq(
        api_key="k", max_retries=0, http_client=httpx.Client(transport=transport)))


@pytest.mark.parametrize("status, code", [
    (401, "llm_key_rejected"), (404, "llm_model_missing"), (413, "llm_too_much_data"),
    (429, "llm_busy"), (500, "llm_failed")])
def test_groq_errors_become_clear_errors(monkeypatch, status, code):
    _respond(monkeypatch, status, {"error": {"message": "no"}})
    with pytest.raises(AppError) as error:
        llm.complete([], Settings(llm_model="m"))
    assert error.value.code == code and error.value.next_step


def test_missing_key_is_explained():
    with pytest.raises(AppError) as error:
        llm.complete([], Settings())
    assert "GROQ_API_KEY" in error.value.next_step


def test_unreadable_reply_is_retried_once(monkeypatch):
    replies = ["not json", '```json\n{"a": 1}\n```']
    monkeypatch.setattr(llm, "complete", lambda *_: replies.pop(0))
    assert llm.complete_json([], Settings()) == {"a": 1}
    monkeypatch.setattr(llm, "complete", lambda *_: "[1]")
    with pytest.raises(AppError):
        llm.complete_json([], Settings())


# ---- history and edited SQL --------------------------------------------

def test_history_lists_successes_and_failures(ask, model, session):
    model.add("query", {"sql": "SELECT 1 AS n"}, {"sql": "", "problem": "No."})
    ask("first")
    ask("second")
    items = session.get("/history").json()["history"]
    assert [(i["question"], i["succeeded"]) for i in items] == [("second", False), ("first", True)]
    assert items[1]["sql"] == "SELECT 1 AS n"
    full = session.get("/history?answers=true").json()["messages"]
    assert [m["question"] for m in full] == ["first", "second"]
    assert full[0]["result"]["rows"] == [[1]]


def test_edited_sql_updates_the_answer_and_later_context(ask, model, session):
    model.add("query", {"sql": BY_COUNTRY}, {"sql": "SELECT 1"})
    answer, _ = ask("Customers per country?")
    edited = "SELECT count(*) AS customers FROM customers WHERE country = 'USA'"
    updated = session.post("/sql/run", json={"sql": edited, "message_id": answer["id"]}).json()
    assert updated["chart"]["type"] == "value" and updated["edited"] is True
    stored = session.get("/history?answers=true").json()["messages"][0]
    assert stored["sql"] == edited and stored["follow_ups"] == answer["follow_ups"]
    ask("and now?")
    assert "WHERE country" in str([m for name, m in model.calls if name == "route"][-1])


def test_edited_sql_goes_through_the_same_checks(ask, model, session):
    model.add("query", {"sql": "SELECT 1 AS n"})
    answer, _ = ask("x")
    response = session.post("/sql/run", json={"sql": "DROP TABLE orders",
                                              "message_id": answer["id"]})
    assert response.status_code == 422
    assert session.get("/history").json()["history"][0]["sql"] == "SELECT 1 AS n"
