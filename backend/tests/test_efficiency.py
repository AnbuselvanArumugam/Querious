"""Work that should not be done twice, and replies that should be small."""

import gzip

BY_COUNTRY = "SELECT country, count(*) AS n FROM customers GROUP BY 1 ORDER BY 2 DESC, 1"
TEXT = {"heading": "Customers by country", "headline": "France", "explanation": "France leads."}


def _new_session(client):
    client.headers["X-Session-Id"] = client.post("/sessions").json()["session_id"]


def test_the_same_first_question_uses_the_model_once(client, ask, model):
    model.add("route", {"route": "question", "request": "x", "sql": BY_COUNTRY})
    model.add("insights", TEXT)
    first, _ = ask("Customers per country?")
    calls = len(model.calls)
    _new_session(client)
    again, steps = ask("Customers per country?")
    assert len(model.calls) == calls == 2
    assert again["heading"] == "Customers by country"
    assert again["result"]["rows"] == first["result"]["rows"]
    assert "running" in steps  # the query itself always runs


def test_changed_data_is_explained_again(client, ask, model, session):
    model.add("route", {"route": "question", "request": "x", "sql": BY_COUNTRY})
    model.add("insights", TEXT, {**TEXT, "heading": "New"})
    ask("Customers per country?")
    _new_session(client)
    # Same tables, listed values and row counts, but another result.
    edit = session.post("/edits/preview", json={
        "sql": "UPDATE customers SET country = 'UK' WHERE customer_id = 30"}).json()
    session.post("/edits/apply", json={"edit_id": edit["edit_id"]})
    model.add("route", {"route": "question", "request": "x", "sql": BY_COUNTRY})
    answer, _ = ask("Customers per country?")
    assert answer["heading"] == "New"


def test_a_follow_up_is_never_answered_from_memory(client, ask, model):
    for _ in range(2):
        _new_session(client)
        model.add("route", {"route": "question", "request": "x", "sql": "SELECT 5 AS n"})
        ask("first")
        model.add("route", {"route": "question", "request": "x", "sql": BY_COUNTRY})
        ask("and now?")
    asked = [m[-1]["content"] for name, m in model.calls if name == "route"]
    assert asked.count("and now?") == 2


def test_failed_answers_are_not_remembered(client, ask, model):
    for _ in range(2):
        _new_session(client)
        model.add("route", {"route": "question", "request": "x", "sql": "SELECT nope FROM orders"})
        model.add("query", {"sql": "SELECT 5 AS n"})
        ask("x")
    assert model.count("route") == 2


def test_large_replies_are_compressed(session):
    sql = {"sql": "SELECT a.* FROM order_details a, products b"}
    with session.stream("POST", "/sql/run", json=sql, headers={"Accept-Encoding": "gzip"}) as r:
        raw = b"".join(r.iter_raw())
    assert r.headers["content-encoding"] == "gzip"
    assert len(raw) < len(gzip.decompress(raw)) / 3
    plain = session.post("/sql/run", json=sql, headers={"Accept-Encoding": "identity"})
    assert "content-encoding" not in plain.headers
    excel = session.get("/export?table=orders&format=xlsx")
    assert "content-encoding" not in excel.headers and excel.content[:2] == b"PK"


def test_the_chat_stream_is_not_held_back_by_compression(session, model):
    model.add("route", {"route": "chat", "reply": "hi " * 2_000})
    reply = session.post("/chat", json={"question": "x", "request_id": "request-1"},
                         headers={"Accept-Encoding": "gzip"})
    assert "content-encoding" not in reply.headers
