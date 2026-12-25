"""Logging in. The tokens here are made like Firebase's, with a key of our own."""

import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, HTTPServer

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from main import create_app
from modules.config import FirebaseSettings, Settings

PROJECT = "querious-test"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def google(monkeypatch):
    """Serves the public key, as Google does, and counts how often it is asked."""
    class Handler(BaseHTTPRequestHandler):
        calls = 0
        status = 200

        def do_GET(self):
            Handler.calls += 1
            public = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(KEY.public_key()))
            self.send_response(Handler.status)
            self.end_headers()
            self.wfile.write(json.dumps({"keys": [{**public, "kid": "k1", "use": "sig"}]}).encode())

        def log_message(self, *_args):
            pass
    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr("modules.accounts.KEYS_URL", f"http://127.0.0.1:{server.server_port}/")
    yield Handler
    server.shutdown()
    server.server_close()


@pytest.fixture
def with_accounts(settings):
    return replace(settings, firebase=FirebaseSettings(PROJECT, "public-key", "x.firebaseapp.com"))


@pytest.fixture
def api(with_accounts, google):
    with TestClient(create_app(with_accounts)) as client:
        yield client


def token(user="ana", key=KEY, algorithm="RS256", kid="k1", drop=(), **changes):
    now = int(time.time())
    claims = {"iss": f"https://securetoken.google.com/{PROJECT}", "aud": PROJECT, "sub": user,
              "auth_time": now, "iat": now, "exp": now + 3600, "email": f"{user}@example.com",
              "email_verified": True, **changes}
    return jwt.encode({k: v for k, v in claims.items() if k not in drop}, key,
                      algorithm=algorithm, headers={"kid": kid})


def login(user="ana", session_id=None, **changes):
    headers = {"Authorization": f"Bearer {token(user, **changes)}"}
    return {**headers, "X-Session-Id": session_id} if session_id else headers


def open_session(api, user="ana", session_id=None):
    reply = api.post("/sessions", headers=login(user, session_id))
    assert reply.status_code == 201, reply.text
    return reply.json()


# ---- Tokens ------------------------------------------------------------

def test_a_real_login_works(api):
    session_id = open_session(api)["session_id"]
    assert api.get("/datasets", headers=login("ana", session_id)).status_code == 200


NOW = int(time.time())
PUBLIC_AS_SECRET = b"public-key-used-as-a-secret-of-enough-length"


@pytest.mark.parametrize("bad", [
    lambda: token(key=OTHER_KEY),  # signed by someone else
    lambda: token(key=None, algorithm="none"),  # not signed
    lambda: token(key=PUBLIC_AS_SECRET, algorithm="HS256"),  # another kind of signature
    lambda: token(aud="another-project"),
    lambda: token(iss="https://securetoken.google.com/another-project"),
    lambda: token(iss=f"https://evil.example/{PROJECT}"),
    lambda: token(exp=NOW - 600, iat=NOW - 4200),
    lambda: token(iat=NOW + 6000, exp=NOW + 9000),
    lambda: token(user=""),
    lambda: token(user="x" * 200),
    lambda: token(kid="unknown"),
    lambda: token(drop=["exp"]),
    lambda: token(drop=["sub"]),
    lambda: token()[:-8] + "AAAAAAAA",
    lambda: "not.a.token",
    lambda: "",
])
def test_bad_tokens_are_refused(api, bad):
    reply = api.post("/sessions", headers={"Authorization": f"Bearer {bad()}"})
    assert reply.status_code == 401, reply.text
    assert reply.json()["error"]["code"] == "signed_out"


def test_the_payload_cannot_be_changed(api):
    head, _, signature = token("ana").split(".")
    forged = ".".join([head, token("ben").split(".")[1], signature])
    assert api.post("/sessions", headers={"Authorization": f"Bearer {forged}"}).status_code == 401


def test_the_email_address_must_be_confirmed(api):
    for claims in ({"email_verified": False}, {"drop": ["email_verified"]},
                   {"email_verified": "true"}):
        reply = api.post("/sessions", headers=login(**claims))
        assert reply.status_code == 403
        assert reply.json()["error"]["code"] == "email_not_verified"


def test_every_route_needs_a_login_except_the_open_ones(api):
    session_id = open_session(api)["session_id"]
    paths = [(method.upper(), path) for path, methods in api.get("/openapi.json").json()[
        "paths"].items() for method in methods]
    assert len(paths) >= 18
    for method, path in paths:
        reply = api.request(method, path.replace("{dataset_id}", "ds_1"),
                            headers={"X-Session-Id": session_id})
        assert reply.status_code == (200 if path in ("/health", "/config") else 401), path


def test_invented_tokens_do_not_make_the_server_call_google_again(api, google):
    open_session(api)
    for i in range(20):
        api.post("/sessions", headers=login(kid=f"made-up-{i}"))
    assert google.calls == 1


def test_known_keys_keep_working_when_google_is_down(api, google, monkeypatch):
    open_session(api)
    google.status = 500
    monkeypatch.setattr("modules.accounts.KEYS_LAST_SECONDS", -1)
    monkeypatch.setattr("modules.accounts.RETRY_SECONDS", -1)
    open_session(api)
    assert google.calls == 2


def test_a_server_without_keys_says_so(with_accounts, google):
    google.status = 500
    with TestClient(create_app(with_accounts)) as client:
        reply = client.post("/sessions", headers=login())
        assert reply.status_code == 503
        assert reply.json()["error"]["code"] == "login_unavailable"


# ---- Whose data --------------------------------------------------------

def test_an_account_finds_its_data_on_another_device(api):
    first = open_session(api)
    headers = login("ana", first["session_id"])
    api.post("/datasets", headers=headers, files={"file": ("mine.csv", b"a,b\n1,2\n")})
    second = open_session(api)  # no session id: a new browser
    assert second["session_id"] == first["session_id"]
    assert (first["created"], second["created"]) == (True, False)
    assert "mine" in [d["name"].removesuffix(".csv") for d in second["datasets"]]


@pytest.mark.parametrize("method, path, body", [
    ("GET", "/datasets", None), ("GET", "/schema", None), ("GET", "/history", None),
    ("GET", "/export?table=orders", None), ("GET", "/pins", None), ("PUT", "/pins", {"pins": []}),
    ("POST", "/sql/run", {"sql": "SELECT 1"}), ("POST", "/edits/undo", {}),
    ("POST", "/edits/preview", {"sql": "DELETE FROM orders"}),
    ("POST", "/edits/apply", {"edit_id": "x"}),
    ("POST", "/chat", {"question": "x", "request_id": "request-1"}),
    ("PATCH", "/datasets/ds_1", {"active": False}), ("DELETE", "/datasets/ds_1", None)])
def test_knowing_the_id_of_someone_elses_session_is_not_enough(api, method, path, body):
    session_id = open_session(api, "ana")["session_id"]
    reply = api.request(method, path, headers=login("ben", session_id), json=body)
    assert reply.status_code == 404
    unknown = api.request(method, path, headers=login("ben", "a" * 43), json=body)
    assert reply.json() == unknown.json()  # so it does not show which ids exist


def test_someone_elses_session_cannot_be_uploaded_to_or_claimed(api):
    session_id = open_session(api, "ana")["session_id"]
    assert api.post("/datasets", headers=login("ben", session_id),
                    files={"file": ("a.csv", b"a\n1\n")}).status_code == 404
    assert open_session(api, "ben", session_id)["session_id"] != session_id
    assert open_session(api, "ana")["session_id"] == session_id


def test_two_tabs_get_the_same_session(api):
    with ThreadPoolExecutor(6) as pool:
        ids = {r["session_id"] for r in pool.map(lambda _: open_session(api), range(6))}
    assert len(ids) == 1


def test_work_from_before_the_account_is_kept(settings, with_accounts, google):
    with TestClient(create_app(settings)) as guest:
        session_id = guest.post("/sessions").json()["session_id"]
        guest.post("/datasets", headers={"X-Session-Id": session_id},
                   files={"file": ("old.csv", b"a\n1\n")})
    with TestClient(create_app(with_accounts)) as api:
        assert api.get("/datasets", headers=login("ana", session_id)).status_code == 404
        assert open_session(api, "ana", session_id)["session_id"] == session_id
        assert open_session(api, "ben", session_id)["session_id"] != session_id
    # It still belongs to the account after a restart, and when accounts are off.
    with TestClient(create_app(with_accounts)) as api:
        assert open_session(api, "ana")["session_id"] == session_id
    with TestClient(create_app(settings)) as guest:
        assert guest.get("/datasets", headers={"X-Session-Id": session_id}).status_code == 404


def test_accounts_keep_their_data_longer(with_accounts, google):
    app = create_app(replace(with_accounts, session_ttl_hours=1, account_ttl_days=2))
    with TestClient(app) as api:
        folder = app.state.store.root / open_session(api)["session_id"]

        def age(hours):
            os.utime(folder, (time.time() - hours * 3600,) * 2)
            app.state.store.remove_expired()
            return folder.is_dir()
        assert age(47) and not age(49)
        assert open_session(api)["created"] is True


@pytest.mark.parametrize("isolated", [False, True])
def test_deleting_an_account_removes_everything(with_accounts, google, isolated):
    app = create_app(replace(with_accounts, isolate_sessions=isolated))
    with TestClient(app) as api:
        first = open_session(api, "ana")["session_id"]
        other = open_session(api, "ben")["session_id"]
        assert api.delete("/account", headers=login("ana")).json() == {"deleted": True}
        assert not (app.state.store.root / first).exists()
        assert api.get("/datasets", headers=login("ana", first)).status_code == 404
        assert api.get("/datasets", headers=login("ben", other)).status_code == 200
        assert api.delete("/account", headers=login("ana")).status_code == 200  # again is fine


def test_a_running_query_cannot_bring_deleted_data_back(with_accounts, google):
    app = create_app(replace(with_accounts, isolate_sessions=True, query_timeout_seconds=2))
    slow = "SELECT count(*) FROM range(1000000) a, range(1000000) b WHERE a.range + b.range = -1"
    with TestClient(app) as api, ThreadPoolExecutor(3) as pool:
        session_id = open_session(api)["session_id"]
        running = [pool.submit(api.post, "/sql/run", json={"sql": slow},
                               headers=login("ana", session_id)) for _ in range(3)]
        time.sleep(0.5)
        api.delete("/account", headers=login())
        assert {r.result().status_code for r in running} <= {404, 408}
        assert not (app.state.store.root / session_id).exists()


def test_question_limits_follow_the_account(with_accounts, google, model):
    model.add("route", *[{"route": "chat", "reply": "hi"}] * 9)
    limited = replace(with_accounts, questions_per_visitor=1, client_ip_header="X-Real-IP")
    with TestClient(create_app(limited)) as api:
        def ask(user, address, number):
            headers = login(user, open_session(api, user)["session_id"])
            return api.post("/chat", headers={**headers, "X-Real-IP": address}, json={
                "question": "x", "request_id": f"request-{number}"}).text
        assert '"text": "hi"' in ask("ana", "203.0.113.1", 1)
        assert "visitor_limit" in ask("ana", "203.0.113.2", 2)  # another network, same person
        assert '"text": "hi"' in ask("ben", "203.0.113.1", 3)  # same network, another person


# ---- Settings, pins and the website ------------------------------------

def test_the_website_learns_how_to_log_in(api, client):
    assert api.get("/config").json() == {"accounts": {
        "apiKey": "public-key", "authDomain": "x.firebaseapp.com", "projectId": PROJECT}}
    assert client.get("/config").json() == {"accounts": None}


def test_half_a_setup_is_refused(monkeypatch):
    monkeypatch.setenv("FIREBASE_PROJECT_ID", "demo")
    monkeypatch.delenv("FIREBASE_API_KEY", raising=False)
    with pytest.raises(ValueError, match="FIREBASE_API_KEY"):
        Settings.from_env()
    monkeypatch.setenv("FIREBASE_API_KEY", "key")
    assert Settings.from_env().firebase.auth_domain == "demo.firebaseapp.com"


def test_the_browser_may_send_a_login(api):
    reply = api.options("/pins", headers={
        "Origin": "http://localhost:5173", "Access-Control-Request-Method": "PUT",
        "Access-Control-Request-Headers": "authorization,x-session-id"})
    assert reply.status_code == 200
    assert "PUT" in reply.headers["access-control-allow-methods"]


def test_pins_are_stored_with_the_data(session):
    assert session.get("/pins").json() == {"pins": None}
    pins = [{"id": "1", "sql": "SELECT 1", "heading": "Été"}]
    assert session.put("/pins", json={"pins": pins}).status_code == 200
    assert session.get("/pins").json() == {"pins": pins}
    assert session.put("/pins", json={"pins": [{}] * 101}).status_code == 422
    assert session.put("/pins", json={"pins": []}).json() == {"pins": []}
