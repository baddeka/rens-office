"""Only on the windows-check branch: a computer that has no Claude Code yet, and the office with the real one.

Nobody is signed in there, so nobody's limits are used."""

import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

import pytest

from .terminal import WINDOWS, Terminal
from .test_launchers import ROOT, SETTING_UP, newest, origin, person  # noqa: F401 (fixtures)

pytestmark = pytest.mark.skipif(not os.environ.get("RENS_OFFICE_TRY_CLAUDE"), reason="installs Claude Code")
BASE = "http://127.0.0.1:8140"


def ask(path, body=None):
    data = None if body is None else json.dumps(body).encode()
    asked = urllib.request.Request(BASE + path, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(asked, timeout=60) as answer:
        return json.loads(answer.read().decode())


def test_a_computer_without_claude_code(origin, newest, person, tmp_path):  # noqa: F811
    home = Path(person["HOME"])
    for file in (home / ".local/bin").glob("claude*"):
        file.unlink()
    person |= {"RENS_OFFICE_REPO": origin}
    if WINDOWS:
        command = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
                   f"Get-Content -Raw '{ROOT / 'install.ps1'}' | Invoke-Expression"]
    else:
        command = ["sh", "-c", f"cat '{ROOT / 'install.sh'}' | sh"]
    window = Terminal(command, cwd=tmp_path, env=person)
    try:
        window.wait_for("Sign in to Claude", SETTING_UP)
        time.sleep(15)
    finally:
        print(window.shown)
    before = len(window.shown)
    window.press("\x03")
    time.sleep(10)
    print("-------- after Ctrl+C\n" + window.shown[before:])
    window.close()

    programs = home / ".local" / "bin"
    folder = home / "rens-office"
    print(sorted(p.name for p in programs.iterdir()))
    env = {**person, "PATH": f"{programs}{os.pathsep}{person['PATH']}"}
    with open(tmp_path / "said.txt", "w+b") as said:
        python = folder / (".venv/Scripts/python.exe" if WINDOWS else ".venv/bin/python")
        office = subprocess.Popen([str(python), "-m", "office.server", "--port", "8140"], cwd=folder, env=env,
                                  stdout=said, stderr=subprocess.STDOUT)
        try:
            for _ in range(120):
                try:
                    signed = ask("/api/claude")
                    break
                except OSError:
                    time.sleep(0.5)
            print("Claude Code:", signed)
            ask("/api/projects/new", {"name": "Проверка сайта"})
            ask("/api/task", {"text": "Сделай страницу\nс одной кнопкой", "developer": "frontend"})
            started = time.monotonic()
            while time.monotonic() - started < 90:
                state = ask("/api/state")
                if state["agents"]["frontend"]["status"] == "idle":
                    break
                time.sleep(0.5)
            print(f"frontren took {time.monotonic() - started:.1f} s:", state["agents"]["frontend"])
            for log in (home / "Rens Projects").glob("*/.rens-office/*.jsonl"):
                print(log.name, log.read_text(encoding="utf-8"))
            assert signed == {"installed": True, "signed_in": False}
            assert state["agents"]["frontend"]["status"] == "idle"
        finally:
            office.kill()
            office.wait()
            said.seek(0)
            print("-------- the office said\n" + said.read().decode("utf-8", "replace"))
