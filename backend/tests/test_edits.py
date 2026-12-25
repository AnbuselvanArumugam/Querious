import csv
import io

import openpyxl
import pytest


@pytest.fixture
def people(upload):
    return upload("people.csv", "id,name,city,age\n1,Asha,Pune,31\n2,Ravi,Delhi,45\n"
                                "3,Meera,Pune,28\n4,Dev,,52\n")


@pytest.fixture
def rows(run):
    return lambda table="people": run(f"SELECT * FROM {table}")["result"]["rows"]


@pytest.fixture
def preview(session):
    def send(sql, status=200):
        response = session.post("/edits/preview", json={"sql": sql})
        assert response.status_code == status, response.text
        return response.json()
    return send


@pytest.fixture
def apply(session):
    def send(edit, status=200):
        response = session.post("/edits/apply", json={"edit_id": edit["edit_id"]})
        assert response.status_code == status, response.text
        return response.json()
    return send


def test_chat_proposes_a_change_but_does_not_apply_it(people, ask, model, rows, apply, session):
    before = rows()
    model.add("route", {"route": "edit", "request": "Set Ravi's city to Mumbai"})
    model.add("edit", {"sql": "UPDATE people SET city = 'Mumbai' WHERE name = 'Ravi'",
                       "summary": "Set the city to Mumbai for Ravi"})
    answer, _ = ask("move Ravi to Mumbai")
    edit = answer["edit"]
    assert answer["kind"] == "edit" and edit["state"] == "proposed" and edit["affected_rows"] == 1
    assert edit["samples"] == [{"before": [2, "Ravi", "Delhi", 45],
                                "after": [2, "Ravi", "Mumbai", 45]}]
    assert rows() == before
    result = apply(edit)
    assert result["changes"][0]["summary"] == "Set the city to Mumbai for Ravi"
    assert rows()[1][2] == "Mumbai"
    stored = session.get("/history?answers=true").json()["messages"][0]
    assert stored["edit"]["state"] == "applied"


@pytest.mark.parametrize("sql, affected", [
    ("UPDATE people SET age = age + 1", 4),
    ("UPDATE people SET city = 'Pune' WHERE city IN ('Pune', 'Delhi')", 1),
    ("DELETE FROM people WHERE city IS NULL", 1),
    ("INSERT INTO people (id, name) VALUES (5, 'Zed'), (6, 'Yan')", 2),
    ("ALTER TABLE people ADD COLUMN email VARCHAR", 4),
    ("ALTER TABLE people RENAME COLUMN city TO town", 4),
    ("ALTER TABLE people DROP COLUMN age", 4),
    ("ALTER TABLE people ALTER age TYPE VARCHAR", 4),
    ("UPDATE people SET city = (SELECT min(city) FROM suppliers_x) WHERE id = 1", None),
    ("DELETE FROM people USING customers WHERE people.id = customers.customer_id", 4),
])
def test_undo_restores_exactly_the_previous_data(people, session, preview, apply, rows, sql,
                                                 affected):
    if affected is None:
        assert "suppliers_x" in preview(sql, 422)["error"]["message"]
        return
    before = (rows(), session.get("/schema").json()["tables"][-1])
    edit = preview(sql)
    assert edit["affected_rows"] == affected
    apply(edit)
    assert (rows(), session.get("/schema").json()["tables"][-1]) != before
    assert session.post("/edits/undo").json()["changes"] == []
    assert (rows(), session.get("/schema").json()["tables"][-1]) == before


def test_undo_steps_back_through_several_changes(people, session, preview, apply, rows):
    states = [rows()]
    for age in (1, 2, 3):
        apply(preview(f"UPDATE people SET age = {age}"))
        states.append(rows())
    changes = session.get("/datasets").json()["changes"]
    assert len(changes) == 3
    for expected in reversed(states[:-1]):
        assert session.post("/edits/undo").status_code == 200
        assert rows() == expected
    error = session.post("/edits/undo")
    assert error.status_code == 409 and error.json()["error"]["code"] == "nothing_to_undo"


def test_the_uploaded_file_never_changes(people, settings, preview, apply):
    path = next(settings.data_dir.rglob(f"{people['id']}.csv"))
    before = path.read_bytes()
    apply(preview("DELETE FROM people"))
    assert path.read_bytes() == before


def test_applying_twice_changes_the_data_once(people, preview, apply, rows):
    edit = preview("UPDATE people SET age = age + 1 WHERE id = 1")
    apply(edit)
    apply(edit)
    assert rows()[0][3] == 32


def test_an_outdated_preview_is_refused(people, preview, apply):
    first, second = preview("DELETE FROM people WHERE id = 1"), preview("DELETE FROM people")
    apply(first)
    assert apply(second, 409)["error"]["code"] == "preview_outdated"


def test_an_undone_change_cannot_be_applied_again(people, session, preview, apply):
    edit = preview("DELETE FROM people")
    apply(edit)
    session.post("/edits/undo")
    assert apply(edit, 409)["error"]["code"] == "edit_finished"


def test_change_that_matches_nothing(people, preview):
    assert preview("DELETE FROM people WHERE id = 99", 422)["error"]["code"] == "no_rows_match"
    preview("UPDATE people SET id = id", 422)


@pytest.mark.parametrize("sql", [
    "SELECT * FROM people", "DROP TABLE people", "TRUNCATE people", "CREATE TABLE x (a INT)",
    "DELETE FROM people; DELETE FROM customers", "ALTER TABLE people RENAME TO folk",
    "DELETE FROM _querious.datasets", "UPDATE _querious.edits SET state = 'x'",
    "UPDATE people SET name = (SELECT max(id) FROM _querious.datasets)",
    "UPDATE people SET name = (SELECT content FROM read_text('/etc/passwd'))",
    "INSERT INTO people SELECT * FROM read_csv('/etc/passwd')",
    "DELETE FROM people RETURNING *", "INSERT INTO people VALUES (1) ON CONFLICT DO NOTHING",
    "UPDATE people SET name = repeat('x', 1000000000)", "ALTER SEQUENCE s RESTART",
    "COPY people FROM 'x.csv'", "SET memory_limit = '1GB'", "", "nonsense"])
def test_only_one_simple_change_is_allowed(people, preview, rows, sql):
    before = rows()
    assert preview(sql or " ", 422)["error"]["next_step"]
    assert rows() == before


def test_a_change_that_fails_is_corrected(people, ask, model):
    model.add("route", {"route": "edit", "request": "x"})
    model.add("edit", {"sql": "UPDATE people SET town = 'x'"},
              {"sql": "UPDATE people SET city = 'x'", "summary": "Set city to x"})
    answer, _ = ask("x")
    assert answer["edit"]["affected_rows"] == 4 and model.count("edit") == 2


def test_unclear_change_asks_instead_of_guessing(ask, model):
    model.add("route", {"route": "edit", "request": "delete the bad rows"})
    model.add("edit", {"sql": "", "problem": "Which rows count as bad?"})
    assert ask("delete the bad rows")[0]["error"]["message"] == "Which rows count as bad?"


def test_removing_a_dataset_removes_its_changes(people, session, preview, apply):
    apply(preview("DELETE FROM people WHERE id = 1"))
    assert session.delete(f"/datasets/{people['id']}").json()["changes"] == []
    assert session.post("/edits/undo").status_code == 409


# ---- export ------------------------------------------------------------

def test_csv_export_has_the_current_version_and_escapes(upload, session, preview, apply):
    upload("odd.csv", 'note,"a, b"\n"say ""hi"", ok",1\n"two\nlines",2\n')
    apply(preview("UPDATE odd SET a_b = 9 WHERE a_b = 2"))
    response = session.get("/export", params={"table": "odd", "format": "csv"})
    assert 'filename="odd.csv"' in response.headers["content-disposition"]
    assert list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"), newline=""))) == [
        ["note", "a_b"], ['say "hi", ok', "1"], ["two\nlines", "9"]]


def test_excel_export(upload, session, settings):
    upload("x.csv", "f,n,d\n=1+1,2.5,2026-12-23\nplain,,\n")
    response = session.get("/export", params={"table": "x", "format": "xlsx"})
    sheet = openpyxl.load_workbook(io.BytesIO(response.content)).active
    values = [[c.value for c in row] for row in sheet.iter_rows()]
    assert values[0] == ["f", "n", "d"] and values[1][:2] == ["=1+1", 2.5]
    assert sheet["A2"].data_type == "s"  # text, not a formula
    assert not list(settings.data_dir.rglob("exports/*"))


@pytest.mark.parametrize("params", [
    {"table": "nope"}, {"table": "people", "format": "pdf"}, {"table": "_querious.edits"}])
def test_bad_exports(session, params):
    response = session.get("/export", params=params)
    assert response.status_code in (404, 422) and response.json()["error"]["next_step"]
