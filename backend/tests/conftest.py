import json
import os
import tempfile
import uuid

# main.py builds the real app on import; keep that away from backend/data.
os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="querious-tests-"))

import pytest
from fastapi.testclient import TestClient

from main import create_app
from modules.chat import Remembered
from modules.config import Settings


@pytest.fixture
def settings(tmp_path):
    return Settings(data_dir=tmp_path, max_upload_mb=1, query_timeout_seconds=1,
                    max_result_rows=100, isolate_sessions=False,
                    sessions_per_hour=1000, allowed_hosts=("testserver",),
                    allowed_origins=("http://localhost:5173",))


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as c:
        yield c


@pytest.fixture
def session(client):
    """A client that already has a session holding the Northwind sample."""
    client.headers["X-Session-Id"] = client.post("/sessions").json()["session_id"]
    return client


@pytest.fixture
def upload(session):
    def send(name, content, status=201):
        content = content.encode() if isinstance(content, str) else content
        response = session.post("/datasets", files={"file": (name, content)})
        assert response.status_code == status, response.text
        return response.json()
    return send


@pytest.fixture
def run(session):
    def query(sql, status=200):
        response = session.post("/sql/run", json={"sql": sql})
        assert response.status_code == status, response.text
        return response.json()
    return query


class FakeModel:
    """Stands in for llm.complete(). Queue replies per agent, then look at `calls`."""

    AGENTS = {"You route messages": "route", "You write DuckDB SQL": "query",
              "You turn a requested data change": "edit", "You explain the result": "insights"}

    def __init__(self):
        self.replies = {"route": [], "query": [], "edit": [], "insights": []}
        self.calls = []

    def add(self, agent, *replies):
        self.replies[agent] += replies

    def __call__(self, messages, settings, quick=False):
        system = messages[0]["content"]
        agent = next(name for start, name in self.AGENTS.items() if system.startswith(start))
        self.calls.append((agent, messages))
        queue = self.replies[agent]
        reply = queue.pop(0) if queue else {"route": {"route": "question", "request": ""}}.get(
            agent, {})
        if isinstance(reply, Exception):
            raise reply
        return reply if isinstance(reply, str) else json.dumps(reply)

    def count(self, agent):
        return sum(1 for name, _ in self.calls if name == agent)


@pytest.fixture
def model(monkeypatch):
    fake = FakeModel()
    monkeypatch.setattr("modules.chat._remembered", Remembered())
    monkeypatch.setattr("modules.llm.complete", fake)
    return fake


@pytest.fixture
def ask(session):
    """Send a chat message and return (final reply, list of steps shown)."""
    def send(question, request_id=None):
        response = session.post("/chat", json={
            "question": question, "request_id": request_id or uuid.uuid4().hex})
        assert response.status_code == 200, response.text
        events = [
            (block.split("\n")[0].removeprefix("event: "),
             json.loads(block.split("\n")[1].removeprefix("data: ")))
            for block in response.text.strip().split("\n\n") if not block.startswith(":")]
        assert events[-1][0] == "result"
        return events[-1][1], [e[1]["step"] for e in events[:-1]]
    return send
