"""SQL typed into the chat box."""

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from main import create_app
from modules import own_sql

TABLES = ["customers", "orders", "products", "order_details"]


@pytest.mark.parametrize("text, change", [
    ("SELECT * FROM customers", False),
    ("select country, count(*) from customers group by country;", False),
    ("  -- the best ones\nSELECT name FROM customers LIMIT 3", False),
    ("/* note */ WITH a AS (SELECT 1 AS n) SELECT n FROM a", False),
    ("```sql\nSELECT * FROM orders\n```", False),
    ("SELECT * FROM a_table_that_is_not_there", False),
    ("SELECT * FORM x FROM orders", False),
    ("SELECT * FROM customers WHERE city = 'the city that never sleeps?'", False),
    ("UPDATE customers SET city = 'Pune' WHERE city = 'London'", True),
    ("DELETE FROM orders WHERE order_id = 1", True),
    ("INSERT INTO customers (customer_id) VALUES (1)", True),
    ("ALTER TABLE customers DROP COLUMN phone; SELECT 1", True),
    ("DROP TABLE customers;", False),
])
def test_clear_sql(text, change):
    own = own_sql.find(text, TABLES)
    assert own and own.is_certain and own.is_change is change


@pytest.mark.parametrize("text", [
    "SELECT company_name FROM customers", "select 1 + 1", "SELECT customers FROM orders"])
def test_text_that_might_be_sql(text):
    own = own_sql.find(text, TABLES)
    assert own and not own.is_certain


@pytest.mark.parametrize("text", [
    "Customers per country?", "Select customers from London", "select the top 5 products",
    "Select the customers whose total > 100 from last year", "Selected orders by month",
    "With orders from 2025, show the total for each month", "Update the city to Pune",
    "update city to Pune for customers in London", "Delete the rows where price = 0",
    "delete from the list every customer in London", "Insert a new customer called Ana",
    "Show tables", "What does SELECT * FROM customers do?", "drop the phone column", "with", ""])
def test_questions_are_not_sql(text):
    assert own_sql.find(text, TABLES) is None


def test_a_query_runs_without_the_model(ask, model):
    sql = "SELECT country, count(*) AS customers\nFROM customers -- all\nGROUP BY 1 ORDER BY 2 DESC"
    answer, steps = ask(sql)
    assert answer["kind"] == "answer" and answer["sql"] == sql and answer["own"]
    assert answer["heading"] == "Your query on customers" and answer["chart"]["type"] == "bar"
    assert steps == ["checking", "running"]
    assert model.calls == []


def test_it_works_without_a_groq_key_and_costs_no_questions(settings, model):
    app = create_app(replace(settings, groq_api_key="", questions_per_minute=1))
    with TestClient(app) as client:
        headers = {"X-Session-Id": client.post("/sessions").json()["session_id"]}
        for i in range(4):
            reply = client.post("/chat", headers=headers, json={
                "question": "SELECT 1 + 1 AS n", "request_id": f"request-{i}"}).text
            assert '"rows": [[2]]' in reply


def test_a_change_is_previewed_applied_and_undone(session, ask, run, model):
    count = "SELECT count(*) FROM customers WHERE city = 'Pune'"
    reply, _ = ask("UPDATE customers SET city = 'Pune' WHERE city = 'London'")
    assert reply["kind"] == "edit" and reply["edit"]["state"] == "proposed"
    assert run(count)["result"]["rows"] == [[0]]  # nothing has happened yet
    session.post("/edits/apply", json={"edit_id": reply["edit"]["edit_id"]})
    assert run(count)["result"]["rows"][0][0] == reply["edit"]["affected_rows"] > 0
    session.post("/edits/undo")
    assert run(count)["result"]["rows"] == [[0]]
    assert model.calls == []


@pytest.mark.parametrize("sql", [
    "DROP TABLE customers", "DROP TABLE customers;", "CREATE TABLE x AS SELECT * FROM customers",
    "SELECT * FROM _querious.messages", "SELECT * FROM read_csv('/etc/passwd')",
    "SELECT * FROM customers; DELETE FROM customers", "TRUNCATE TABLE customers",
    "DELETE FROM _querious.edits WHERE 1 = 1", "UPDATE customers SET city = getenv('HOME')",
    "WITH a AS (SELECT 1) DELETE FROM customers WHERE 1 = 1"])
def test_the_same_safety_checks_apply(ask, run, model, sql):
    model.add("route", {"route": "chat", "reply": "no"})
    reply, _ = ask(sql)
    assert reply["kind"] in ("error", "message")
    assert run("SELECT count(*) FROM customers")["result"]["rows"] == [[30]]


def test_a_mistake_in_clear_sql_is_shown(ask, model):
    reply, _ = ask("SELECT nme FROM customers LIMIT 5")
    assert reply["kind"] == "error" and "nme" in reply["error"]["message"]
    assert model.calls == []


def test_english_that_looks_like_sql_becomes_a_question(ask, model):
    model.add("query", {"sql": "SELECT count(*) AS n FROM orders"})
    reply, _ = ask("Select customers from orders")
    assert reply["kind"] == "answer" and "own" not in reply
    assert model.count("route") == 1


def test_a_question_can_follow_typed_sql(ask, model):
    sql = "SELECT country, count(*) AS n FROM customers GROUP BY 1"
    ask(sql)
    model.add("query", {"sql": sql + " LIMIT 3"})
    assert ask("now only 3 of them")[0]["result"]["row_count"] == 3
    assert str(model.calls[0]).count("GROUP BY 1") == 1  # it is sent once, not twice


def test_long_sql_is_fine_but_long_questions_are_not(ask, model):
    longer = "SELECT " + ", ".join(f"{i} AS a{i}" for i in range(300)) + " FROM customers LIMIT 1"
    assert len(longer) > 2_000 and ask(longer)[0]["kind"] == "answer"
    assert ask("why? " * 500)[0]["error"]["code"] == "question_too_long"
    assert model.calls == []
