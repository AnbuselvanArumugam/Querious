"""One visitor must not be able to slow down, fill up or lock out the server."""

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import httpx
import psutil
import pytest
import uvicorn
from fastapi.testclient import TestClient

from main import create_app
from modules.config import MySQLSettings, Settings
from modules.validator import validate_sql

SLOW = "SELECT count(*) FROM range(1000000) a, range(1000000) b WHERE a.range + b.range = -1"


@pytest.fixture
def serve():
    """Run a real server, because these tests need requests that overlap."""
    servers = []

    def start(settings):
        app = create_app(replace(settings, isolate_sessions=True, client_ip_header="X-Real-IP",
                                 allowed_hosts=("127.0.0.1",)))
        server = uvicorn.Server(uvicorn.Config(app, port=0, log_level="error"))
        thread = threading.Thread(target=server.run)
        thread.start()
        while not server.started:
            time.sleep(0.02)
        servers.append((server, thread))
        port = server.servers[0].sockets[0].getsockname()[1]
        return httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=60), app
    yield start
    for server, thread in servers:
        server.should_exit = True
        thread.join()


def join(client, address):
    headers = {"X-Real-IP": address}
    session_id = client.post("/sessions", headers=headers).json()["session_id"]
    return {**headers, "X-Session-Id": session_id}


# ---- 1. Many slow requests ---------------------------------------------

def test_a_flood_from_one_visitor_does_not_block_another(serve, settings):
    client, _ = serve(replace(settings, query_timeout_seconds=3))
    attacker, other = join(client, "203.0.113.1"), join(client, "203.0.113.2")
    with ThreadPoolExecutor(60) as pool:
        flood = [pool.submit(client.post, "/sql/run", json={"sql": SLOW}, headers=attacker)
                 for _ in range(50)]
        time.sleep(1)
        started = time.monotonic()
        assert client.get("/datasets", headers=other).status_code == 200
        assert time.monotonic() - started < 2
        codes = [f.result().status_code for f in flood]
    assert set(codes) == {408, 429}


def test_a_busy_dashboard_still_works(serve, settings):
    client, _ = serve(settings)
    headers = join(client, "203.0.113.1")
    with ThreadPoolExecutor(30) as pool:
        replies = list(pool.map(lambda _: client.post(
            "/sql/run", json={"sql": "SELECT count(*) FROM orders"}, headers=headers), range(30)))
    assert {r.status_code for r in replies} == {200}


# ---- 2 and 3. Disk -----------------------------------------------------

def test_sorting_cannot_fill_the_disk(serve, settings):
    client, _ = serve(replace(settings, session_disk_mb=50, session_memory_mb=100,
                              query_timeout_seconds=60))
    headers = join(client, "203.0.113.1")
    folder = settings.data_dir / "sessions" / headers["X-Session-Id"]
    sql = ("SELECT max(rn) FROM (SELECT row_number() OVER (ORDER BY 'text ' || "
           "(a.range * 7919 % 1000003) DESC, a.range) AS rn FROM range(60000000) a)")

    def used():
        total = 0
        for file in folder.rglob("*"):
            try:
                total += file.stat().st_size
            except OSError:
                pass  # removed while counting
        return total / 1024 / 1024
    with ThreadPoolExecutor(1) as pool:
        reply = pool.submit(client.post, "/sql/run", json={"sql": sql}, headers=headers)
        most = 0
        while not reply.done():
            most = max(most, used())
            time.sleep(0.02)
    assert reply.result().json()["error"]["code"] == "query_too_large"
    assert most < 250  # without a limit this takes more than 1 GB
    assert used() < 20  # and nothing is left behind
    after = client.post("/sql/run", json={"sql": "SELECT count(*) FROM orders"}, headers=headers)
    assert after.status_code == 200


def test_edits_respect_the_row_limit(settings):
    with TestClient(create_app(replace(settings, max_rows_per_table=40))) as client:
        headers = {"X-Session-Id": client.post("/sessions").json()["session_id"]}
        response = client.post("/edits/preview", headers=headers, json={
            "sql": "INSERT INTO customers SELECT * FROM customers"})
        assert response.status_code == 413
        assert "60 rows" in response.json()["error"]["message"]
        # A table that is already over the limit can still be changed.
        assert client.post("/edits/preview", headers=headers, json={
            "sql": "UPDATE order_details SET quantity = 1"}).status_code == 200


def test_edits_cannot_store_huge_text(settings):
    with TestClient(create_app(replace(settings, session_disk_mb=1))) as client:
        headers = {"X-Session-Id": client.post("/sessions").json()["session_id"]}
        response = client.post("/edits/preview", headers=headers, json={
            "sql": "UPDATE customers SET city = lpad(city, 100000, 'x')"})
        assert response.json()["error"]["code"] == "too_much_data"


def test_a_session_has_a_space_limit_and_gets_space_back(settings):
    with TestClient(create_app(replace(settings, session_disk_mb=6))) as client:
        headers = {"X-Session-Id": client.post("/sessions").json()["session_id"]}

        def upload():
            rows = "\n".join(f"{i * 7919 % 1000003},{i * 104729 % 999983}" for i in range(60_000))
            return client.post("/datasets", headers=headers,
                               files={"file": ("a.csv", f"a,b\n{rows}\n".encode())})
        replies = []
        while not replies or replies[-1].status_code == 201 and len(replies) < 12:
            replies.append(upload())
        assert replies[-1].json()["error"]["code"] == "session_full"
        for reply in replies[:-1]:
            client.delete(f"/datasets/{reply.json()['id']}", headers=headers)
        assert upload().status_code == 201


def test_a_full_disk_is_explained(session, monkeypatch):
    usage = type("Usage", (), {"free": 0})
    monkeypatch.setattr("modules.sessions.shutil.disk_usage", lambda _: usage)
    response = session.post("/datasets", files={"file": ("a.csv", b"a\n1\n")})
    assert response.status_code == 507 and response.json()["error"]["next_step"]


# ---- 4. Session processes ----------------------------------------------

def test_the_limit_on_running_processes_is_firm(serve, settings):
    client, app = serve(replace(settings, max_awake_sessions=2, query_timeout_seconds=1))
    visitors = [join(client, f"203.0.113.{i}") for i in range(5)]
    most, done = 0, threading.Event()

    def watch():
        nonlocal most
        while not done.is_set():
            count = sum("spawn_main" in " ".join(p.cmdline())
                        for p in psutil.Process().children() if p.is_running())
            most = max(most, count)
            time.sleep(0.05)
    watcher = threading.Thread(target=watch)
    watcher.start()
    with ThreadPoolExecutor(5) as pool:
        replies = list(pool.map(
            lambda h: client.post("/sql/run", json={"sql": SLOW}, headers=h), visitors))
    done.set()
    watcher.join()
    assert most <= 2
    assert {r.status_code for r in replies} == {408}  # everyone got a turn


# ---- 5. Questions ------------------------------------------------------

def test_questions_are_limited_for_each_visitor(settings, model):
    model.add("route", *[{"route": "chat", "reply": "hi"}] * 9)
    limited = replace(settings, questions_per_visitor=2, client_ip_header="X-Real-IP")
    with TestClient(create_app(limited)) as client:
        def ask(address, number):
            headers = join(client, address)  # a new session every time
            return client.post("/chat", headers=headers, json={
                "question": "x", "request_id": f"request-{number}"}).text
        first = [ask("203.0.113.1", f"a{i}") for i in range(3)]
        assert ["visitor_limit" in text for text in first] == [False, False, True]
        assert '"text": "hi"' in ask("203.0.113.2", "b0")


def test_refused_questions_do_not_fill_the_history(settings, model):
    model.add("route", {"route": "chat", "reply": "hi"})
    with TestClient(create_app(replace(settings, questions_per_minute=1))) as client:
        headers = {"X-Session-Id": client.post("/sessions").json()["session_id"]}
        for i in range(4):
            client.post("/chat", headers=headers, json={
                "question": "x", "request_id": f"request-{i}"})
        assert len(client.get("/history", headers=headers).json()["history"]) == 1


def test_questions_running_at_once_are_limited(serve, settings, monkeypatch):
    gate = threading.Event()

    def slow(messages, settings, quick=False):
        gate.wait(10)
        return '{"route": "chat", "reply": "hi"}'
    monkeypatch.setattr("modules.llm.complete", slow)
    client, _ = serve(settings)
    headers = join(client, "203.0.113.1")

    def ask(i):
        return client.post("/chat", headers=headers, json={
            "question": "x", "request_id": f"request-{i}"}).status_code
    with ThreadPoolExecutor(3) as pool:
        running = [pool.submit(ask, i) for i in range(2)]
        time.sleep(1)
        assert ask(2) == 429
        gate.set()
        assert [f.result() for f in running] == [200, 200]


# ---- 6 to 8. Before a request is accepted ------------------------------

@pytest.mark.parametrize("headers, status", [
    ({}, 401), ({"X-Session-Id": "nope"}, 404), ({"X-Session-Id": "a" * 43}, 404)])
def test_uploads_are_refused_before_they_are_read(client, headers, status):
    response = client.post("/datasets", content=b"not a form", headers={
        **headers, "Content-Type": "multipart/form-data; boundary=x"})
    assert response.status_code == status  # a read body would give 400


def test_only_uploads_may_be_large(session):
    response = session.post("/sql/run", json={"sql": "x" * 100_000})
    assert response.status_code == 413


def test_health_does_not_say_where_mysql_is(settings):
    mysql = MySQLSettings("127.0.0.1", 1, "secret-user", "secret-pw", "secret-db")
    with TestClient(create_app(replace(settings, mysql=mysql))) as client:
        text = client.get("/health").text + client.post("/sessions").text
    assert "secret" not in text and "127.0.0.1" not in text


def test_docs_can_be_switched_off(settings, monkeypatch):
    monkeypatch.setenv("API_DOCS", "false")
    assert Settings.from_env().api_docs is False
    with TestClient(create_app(replace(settings, api_docs=False))) as client:
        assert client.get("/docs").status_code == 404
        assert client.get("/openapi.json").status_code == 404


@pytest.mark.parametrize("host, status", [
    ("localhost:8000", 200), ("127.0.0.1", 200), ("[::1]:8000", 200),
    ("evil.example", 400), ("localhost.evil.example", 400), ("", 400)])
def test_only_known_addresses_are_answered(settings, host, status):
    known = replace(settings, allowed_hosts=Settings().allowed_hosts)
    with TestClient(create_app(known)) as client:
        assert client.get("/health", headers={"Host": host}).status_code == status


def test_every_reply_has_safe_headers(client):
    for response in (client.get("/health"), client.get("/datasets"), client.get("/nope")):
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["cache-control"] == "no-store"


def test_queries_cannot_just_wait():
    assert validate_sql("SELECT sleep_ms(20000)", [])[0] is False
