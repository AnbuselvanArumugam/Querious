"""Set up and start Querious with one command: python run.py

The first run creates a Python environment, installs everything and asks for
your Groq key. Later runs start straight away. Press Ctrl+C to stop.

To switch on logging in with Firebase: python run.py login
"""

import hashlib
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.request
import venv
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND, FRONTEND = ROOT / "backend", ROOT / "frontend"
VENV = BACKEND / "venv"
SETTINGS = BACKEND / ".env"
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
API, SITE = "http://127.0.0.1:8000", "http://localhost:5173"


def stop(message: str):
    sys.exit(f"\n{message}\n")


def check_tools() -> tuple[str, str]:
    if sys.version_info < (3, 10):
        stop("Querious needs Python 3.10 or newer. Get it from https://www.python.org/downloads/")
    node, npm = shutil.which("node"), shutil.which("npm")
    if not node or not npm:
        stop("Querious needs Node.js 22 or newer. Get it from https://nodejs.org/")
    version = subprocess.run([node, "--version"], capture_output=True, text=True).stdout.strip()
    if int(re.sub(r"\D", "", version.split(".")[0]) or 0) < 22:
        stop(f"Querious needs Node.js 22 or newer, and this is {version}. "
             "Get it from https://nodejs.org/")
    return node, npm


def install(name: str, folder: Path, source: Path, commands: list[list]):
    """Run the commands, unless `source` is unchanged since the last time."""
    stamp = folder / ".querious-installed"
    wanted = hashlib.sha256(source.read_bytes()).hexdigest()
    if stamp.exists() and stamp.read_text() == wanted:
        return
    print(f"Installing {name}. This takes a few minutes the first time.")
    for command in commands:
        if subprocess.run(command, cwd=source.parent).returncode:
            stop(f"Installing {name} failed. The reason is shown above. "
                 "Check your internet connection, then run this again.")
    stamp.write_text(wanted)


def read_settings() -> str:
    if not SETTINGS.exists():
        shutil.copy(BACKEND / ".env.example", SETTINGS)
    return SETTINGS.read_text(encoding="utf-8")


def set_value(text: str, name: str, value: str) -> str:
    line = f"{name}={value}"
    text, found = re.subn(rf"^{name}=.*$", lambda _: line, text, flags=re.M)
    return text if found else f"{text.rstrip()}\n{line}\n"


def set_up_login():
    text = read_settings()
    print("Open https://console.firebase.google.com, choose your project, then Project settings,\n"
          "General, Your apps. Copy the part that starts with  const firebaseConfig = {\n"
          "The steps before that are in docs/login.md.\n\nPaste it here:")
    pasted = ""
    while not re.search(r"}\s*;?\s*$", pasted):
        try:
            pasted += input() + "\n"
        except EOFError:
            break
    names = {"FIREBASE_API_KEY": "apiKey", "FIREBASE_AUTH_DOMAIN": "authDomain",
             "FIREBASE_PROJECT_ID": "projectId"}
    for name, key in names.items():
        found = re.search(rf"""["']?{key}["']?\s*:\s*["']([\w.-]+)["']""", pasted)
        if not found:
            stop(f"There is no {key} in that text, so nothing was changed. Copy all of it, "
                 "from  const firebaseConfig = {  to  };")
        text = set_value(text, name, found[1])
    SETTINGS.write_text(text, encoding="utf-8")
    print("\nSaved in backend/.env. Start Querious again and it will ask you to log in.")


def prepare_settings():
    text = read_settings()
    if re.search(r"^GROQ_API_KEY=\S", text, re.M):
        return
    print("\nQuestions need a Groq API key. A free one is at https://console.groq.com/keys")
    key = input("Paste it here, or press Enter to skip: ").strip() if sys.stdin.isatty() else ""
    if key:
        SETTINGS.write_text(set_value(text, "GROQ_API_KEY", key), encoding="utf-8")
        print("Saved in backend/.env, on this computer only.")
    else:
        print("Skipped. You can look around, but questions will not work until you add the key.")


def check_port(port: int):
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", port)) == 0:
            stop(f"Port {port} is already in use. Querious may be running in another window. "
                 "Close it and try again.")


def wait_for(address: str, process: subprocess.Popen, name: str):
    for _ in range(120):
        if process.poll() is not None:
            stop(f"The {name} stopped while starting. The reason is shown above.")
        try:
            urllib.request.urlopen(address, timeout=5).close()
            return
        except OSError:
            time.sleep(0.5)
    stop(f"The {name} did not start in time. Try again.")


def close(*_args):
    raise KeyboardInterrupt


def main():
    signal.signal(signal.SIGTERM, close)  # stop both parts, however this is closed
    node, npm = check_tools()
    for port in (8000, 5173):
        check_port(port)
    if not PYTHON.exists():
        print("Creating a Python environment in backend/venv.")
        venv.create(VENV, with_pip=True)
    install("the backend", VENV, BACKEND / "requirements.txt",
            [[PYTHON, "-m", "pip", "install", "-q", "-r", "requirements.txt"]])
    modules = FRONTEND / "node_modules"
    if not modules.exists():
        modules.mkdir()
    # npm ci empties node_modules, so the stamp is only written after it succeeds.
    install("the frontend", modules, FRONTEND / "package-lock.json",
            [[npm, "ci", "--no-audit", "--no-fund"]])
    prepare_settings()

    running = []
    try:
        print("\nStarting Querious.")
        running.append(subprocess.Popen(
            [PYTHON, "-m", "uvicorn", "main:app", "--port", "8000", "--log-level", "warning"],
            cwd=BACKEND))
        wait_for(f"{API}/health", running[0], "backend")
        running.append(subprocess.Popen(
            [node, "node_modules/vite/bin/vite.js", "--port", "5173", "--strictPort",
             "--logLevel", "warn"], cwd=FRONTEND))
        wait_for(SITE, running[1], "frontend")
        print(f"\nQuerious is running at {SITE}\nPress Ctrl+C in this window to stop it.\n")
        webbrowser.open(SITE)
        while all(process.poll() is None for process in running):
            time.sleep(1)
        print("Part of Querious stopped, so the rest is stopping too. See the message above.")
    except KeyboardInterrupt:
        print("\nStopping.")
    finally:
        for process in reversed(running):
            process.terminate()
        for process in running:
            try:
                process.wait(10)
            except subprocess.TimeoutExpired:
                process.kill()


if __name__ == "__main__":
    if sys.argv[1:] == ["login"]:
        set_up_login()
    else:
        main()
