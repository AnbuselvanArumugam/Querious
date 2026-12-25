import io

import pandas as pd
import pytest


def types(result, session):
    name = result["tables"][0]["name"]
    tables = session.get("/schema").json()["tables"]
    table = next(t for t in tables if t["name"] == name)
    return {c["name"]: c["type"] for c in table["columns"]}


def test_csv_types_are_detected(upload, session):
    result = upload("mixed.csv", (
        "id,code,price,big,flag,day,seen,name\n"
        '1,00123,9.5,"12,34,567",true,2026-01-31,2026-01-31 10:15,Asha\n'
        '2,00456,,"1,200",false,2026-02-01,2026-02-01 11:00,\n'))
    found = types(result, session)
    assert found.pop("seen").startswith("TIMESTAMP")
    assert found == {
        "id": "BIGINT", "code": "VARCHAR", "price": "DOUBLE", "big": "DOUBLE",
        "flag": "BOOLEAN", "day": "DATE", "name": "VARCHAR"}


def test_values_survive_loading(upload, run):
    upload("codes.csv", 'code,big,region\n00123,"12,34,567",NA\n00456,"1,200",N/A\n')
    assert run("SELECT * FROM codes")["result"]["rows"] == [
        ["00123", 1234567.0, "NA"], ["00456", 1200.0, "N/A"]]


def test_long_ids_do_not_lose_digits(upload, run):
    upload("ids.csv", "ref\n12345678901234567890\n12345678901234567891\n")
    assert run("SELECT * FROM ids")["result"]["rows"][1] == ["12345678901234567891"]


def test_null_words_become_null_only_in_typed_columns(upload, run):
    upload("gaps.csv", "n,t\n1,N/A\nN/A,x\n")
    assert run("SELECT * FROM gaps")["result"]["rows"] == [[1, "N/A"], [None, "x"]]


def test_day_first_dates_are_converted_when_clear(upload, run):
    upload("clear.csv", "d\n01/02/2026\n23/12/2026\n")
    assert run("SELECT * FROM clear")["result"]["rows"] == [["2026-02-01"], ["2026-12-23"]]


def test_ambiguous_dates_stay_text_with_a_warning(upload, session):
    result = upload("vague.csv", "d\n01/02/2026\n03/04/2026\n")
    assert types(result, session) == {"d": "VARCHAR"}
    assert "which part is the day" in result["warnings"][0]


def test_awkward_headers_get_usable_names(upload, session):
    result = upload("h.csv", "Order ID,order-id,Group,2024,,Größe\n1,2,3,4,5,6\n")
    assert list(types(result, session)) == [
        "order_id", "order_id_2", "group_value", "column_2024", "column_5", "größe"]


@pytest.mark.parametrize("text", ["a;b\n1;2\n", "a\tb\n1\t2\n", "a|b\n1|2\n"])
def test_other_delimiters(upload, run, text):
    upload("sep.csv", text)
    assert run("SELECT * FROM sep")["result"]["rows"] == [[1, 2]]


@pytest.mark.parametrize("encoding", ["utf-8-sig", "utf-16", "cp1252"])
def test_encodings(upload, run, encoding):
    upload("enc.csv", "city,n\nMálaga,1\n".encode(encoding))
    assert run("SELECT city FROM enc")["result"]["rows"] == [["Málaga"]]


def test_xlsx_with_several_sheets(upload, run):
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as book:
        pd.DataFrame({"n": [1, None], "d": pd.to_datetime(["2026-01-01", "2026-01-02"])}
                     ).to_excel(book, sheet_name="Jan", index=False)
        pd.DataFrame({"n": [2.5]}).to_excel(book, sheet_name="Feb", index=False)
        pd.DataFrame().to_excel(book, sheet_name="Empty", index=False)
    result = upload("sales.xlsx", buffer.getvalue())
    assert [t["name"] for t in result["tables"]] == ["sales_jan", "sales_feb"]
    assert run("SELECT * FROM sales_jan")["result"]["rows"] == [[1, "2026-01-01"], [None, "2026-01-02"]]


def test_old_xls_files_load(upload, run):
    xlwt = pytest.importorskip("xlwt")
    book = xlwt.Workbook()
    sheet = book.add_sheet("S")
    for r, row in enumerate([("name", "n"), ("a", 1), ("b", 2)]):
        for c, value in enumerate(row):
            sheet.write(r, c, value)
    buffer = io.BytesIO()
    book.save(buffer)
    upload("old.xls", buffer.getvalue())
    assert run("SELECT sum(n) FROM old")["result"]["rows"] == [[3]]


@pytest.mark.parametrize("name, content, status", [
    ("empty.csv", "", 400),
    ("header.csv", "a,b\n", 400),
    ("ragged.csv", "a,b\n1,2\n1,2,3\n", 400),
    ("allragged.csv", "a,b\n1,2,3\n4,5,6\n", 400),
    ("binary.csv", b"\x00\x01\x02\x00\x03", 400),
    ("fake.xlsx", "not a workbook", 400),
    ("fake.xls", "not a workbook", 400),
    ("notes.txt", "hello", 415),
    ("noextension", "a\n1\n", 415),
    ("big.csv", "a\n" + "1\n" * 600_000, 413),
])
def test_bad_files_get_a_clear_error(upload, session, name, content, status):
    before = session.get("/datasets").json()
    error = upload(name, content, status)["error"]
    assert error["message"] and error["next_step"]
    assert session.get("/datasets").json() == before
