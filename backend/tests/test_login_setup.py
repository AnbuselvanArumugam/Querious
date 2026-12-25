"""python run.py login: reads what Firebase shows and writes backend/.env."""

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "run.py"
BLOCK = """const firebaseConfig = {
  apiKey: "AIza-Example_123",
  authDomain: "my-app-1.firebaseapp.com",
  projectId: "my-app-1",
  appId: "1:2:web:3"
};"""


@pytest.fixture
def run(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("run", SCRIPT)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    monkeypatch.setattr(script, "SETTINGS", tmp_path / ".env")

    def paste(text):
        lines = iter(text.split("\n"))

        def read(*_args):
            try:
                return next(lines)
            except StopIteration:
                raise EOFError from None
        monkeypatch.setattr("builtins.input", read)
        script.set_up_login()
        return script.SETTINGS.read_text()
    script.SETTINGS.write_text("GROQ_API_KEY=keep-me\nFIREBASE_API_KEY=old\n")
    paste.settings = script.SETTINGS
    return paste


@pytest.mark.parametrize("text", [
    BLOCK, BLOCK.replace('"', "'"), '{"apiKey": "AIza-Example_123", '
    '"authDomain": "my-app-1.firebaseapp.com", "projectId": "my-app-1"}'])
def test_the_block_is_understood(run, text):
    assert run(text).splitlines() == [
        "GROQ_API_KEY=keep-me", "FIREBASE_API_KEY=AIza-Example_123",
        "FIREBASE_AUTH_DOMAIN=my-app-1.firebaseapp.com", "FIREBASE_PROJECT_ID=my-app-1"]


def test_a_wrong_paste_changes_nothing(run):
    before = run.settings.read_text()
    with pytest.raises(SystemExit, match="apiKey"):
        run("hello")
    assert run.settings.read_text() == before
