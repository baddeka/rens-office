"""The real launchers and installers in a terminal, the way a person starts the office: an old copy that updates
itself, and a computer that has nothing yet.

They fetch Python and its packages, so they run only when asked to, with RENS_OFFICE_TRY_LAUNCHERS=1. CI does that on
Windows, macOS and Linux. RENS_OFFICE_TRY_ORIGIN=https://github.com/baddeka/rens-office tries what is published there
instead of the files here.
"""

import os
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

from .terminal import WINDOWS, Terminal

pytestmark = pytest.mark.skipif(not os.environ.get("RENS_OFFICE_TRY_LAUNCHERS"),
                                reason="fetches Python packages: RENS_OFFICE_TRY_LAUNCHERS=1 runs it")

ROOT = Path(__file__).parent.parent
PUBLISHED = os.environ.get("RENS_OFFICE_TRY_ORIGIN")
LAUNCHER = "Rens Office.bat" if WINDOWS else "rens-office.sh"
IDENTITY = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
SETTING_UP = 300  # seconds; the first start downloads Python and the packages
YES, NO = ("y", "n") if WINDOWS else ("\r", "n\r")
QUEUE = 'id="btn-queue"'  # on the page since 0.9.0
OPENED = "opened.txt"  # the addresses the browser was asked for, beside it
SIGNED_IN = "signed-in"  # lies beside the pretend Claude Code when somebody is signed in to it
START_MENU = "AppData/Roaming/Microsoft/Windows/Start Menu/Programs"

# As much of Claude Code as the launchers use. On a Mac the real one can't read from /dev/tty.
CLAUDE = f"""@echo off
if "%2"=="login" (echo yes>"%~dp0{SIGNED_IN}"& echo Signed in.& exit /b 0)
if exist "%~dp0{SIGNED_IN}" (echo {{"loggedIn": true}}) else (echo {{"loggedIn": false}})
""" if WINDOWS else f"""#!/bin/sh
[ "$(tty)" = /dev/tty ] && exit 1
[ "$2" = login ] && echo yes >"${{0%/*}}/{SIGNED_IN}" && echo "Signed in." && exit
[ -e "${{0%/*}}/{SIGNED_IN}" ] && echo '{{"loggedIn": true}}' || echo '{{"loggedIn": false}}'
"""

# What a shell says when it can't make sense of a line, and Python when the office fails or has pages of warnings.
COMPLAINTS = re.compile(r"not recognized|syntax of the command|unexpected at this time|cannot find|not found|"
                        r"Traceback|[Ss]yntax error|could not be set up|Could not|CategoryInfo|Warning")


def git(cwd, *args) -> str:
    return subprocess.run(["git", *IDENTITY, *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def origin(tmp_path) -> str:
    """Where the copies come from: the project's history, with the version being tried as its newest release."""
    if PUBLISHED:
        return PUBLISHED
    bare = tmp_path / "origin.git"
    git(tmp_path, "clone", "-q", "--bare", str(ROOT), str(bare))
    git(ROOT, "--git-dir", str(bare), "--work-tree", str(ROOT), "add", "-A")  # the files as they are now, committed or not
    tried = git(bare, "commit-tree", git(bare, "write-tree"), "-p", git(ROOT, "rev-parse", "HEAD"), "-m", "The version being tried")
    git(bare, "update-ref", "refs/heads/main", tried)
    git(bare, "symbolic-ref", "HEAD", "refs/heads/main")
    git(bare, "tag", "v99.0.0", tried)
    return str(bare)


@pytest.fixture
def newest(origin) -> str:
    """The newest release there."""
    return git(ROOT, "ls-remote", "--tags", "--refs", "--sort=-version:refname", origin, "v*").split("\n")[0].split("/")[-1]


@pytest.fixture
def person(tmp_path) -> dict:
    """The environment of someone with a home folder of their own, a Claude Code that is signed in, and a browser
    that writes down what it is asked to open."""
    home = tmp_path / "Иван Петров"  # Windows names the folder after the person
    programs = home / ".local" / "bin"
    for folder in (programs, home / "Desktop", home / START_MENU):
        folder.mkdir(parents=True)
    claude = programs / ("claude.cmd" if WINDOWS else "claude")
    claude.write_text(CLAUDE)
    claude.chmod(0o755)
    (programs / SIGNED_IN).touch()
    browser = programs / ("browser.cmd" if WINDOWS else "browser")
    browser.write_text(f'@echo %*>>"%~dp0{OPENED}"\n' if WINDOWS else f'#!/bin/sh\necho "$@" >>"${{0%/*}}/{OPENED}"\n')
    browser.chmod(0o755)
    # PSModulePath is what a newer PowerShell leaves for the older one, which can't use it.
    ours = ("RENS_OFFICE", "VIRTUAL_ENV", "CLAUDE_BIN", "PSMODULEPATH")
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(ours)}
    drive, path = os.path.splitdrive(home)
    return {**env, "HOME": str(home), "USERPROFILE": str(home), "HOMEDRIVE": drive, "HOMEPATH": path,
            "BROWSER": f'"{browser.as_posix()}" %s'}


def copy_of(origin: str, version: str, folder: Path) -> Path:
    """An installed copy: the installers check a release out, by its tag."""
    git(folder.parent, "clone", "-q", origin, str(folder))
    git(folder, "-c", "advice.detachedHead=false", "checkout", "-q", version)
    return folder


def open_office(installed: Path, person: dict, port: int) -> Terminal:
    """What the shortcut does, on a port of its own: a second office on the same one only points to the first."""
    launcher = ["cmd.exe", "/c", str(installed / LAUNCHER)] if WINDOWS else [str(installed / LAUNCHER)]
    return Terminal([*launcher, "--port", str(port)], cwd=installed, env=person)


def page(window: Terminal) -> str:
    """The office's page, once its window says where it is."""
    started = time.monotonic()
    window.wait_for("Starting the office", SETTING_UP)
    set_up = time.monotonic()
    window.wait_for("Rens Office: http", SETTING_UP)
    print(f"[set up in {set_up - started:.1f} s, open {time.monotonic() - set_up:.1f} s after that]")
    address = re.search(r"http://127\.0\.0\.1:\d+", window.shown)[0]
    with urllib.request.urlopen(address, timeout=20) as answer:
        return answer.read().decode()


def close(window: Terminal) -> str:
    """Closes the window; the office goes with it. What it showed comes back."""
    address = re.search(r"http://127\.0\.0\.1:\d+", window.shown)
    window.close()
    deadline = time.monotonic() + 20
    while address:
        try:
            urllib.request.urlopen(address[0], timeout=2).close()
        except OSError:
            break
        assert time.monotonic() < deadline, "the office outlived its window"
        time.sleep(0.2)
    print(window.shown)
    return window.shown


def test_a_copy_of_0_8_0_asks_and_moves_on_after_a_yes(origin, newest, person):
    installed = copy_of(origin, "v0.8.0", Path(person["HOME"]) / "rens office")

    window = open_office(installed, person, 8110)
    window.wait_for("Update now")
    window.press(NO)
    assert QUEUE not in page(window)
    assert "Keeping this version" in close(window)

    window = open_office(installed, person, 8110)
    window.wait_for("Update now")
    window.press(YES)
    assert QUEUE in page(window)
    assert f"Updated to {newest}" in close(window)
    assert git(installed, "status", "--porcelain") == ""

    window = open_office(installed, person, 8110)
    assert QUEUE in page(window)
    said = close(window)
    assert "Checking for a new release" in said and "Update now" not in said
    assert not COMPLAINTS.search(said)


def test_a_copy_from_before_releases_pulls_and_goes_on_in_the_new_launcher(origin, newest, person, tmp_path):
    installed = Path(person["HOME"]) / "rens office"
    git(tmp_path, "clone", "-q", origin, str(installed))
    git(installed, "reset", "-q", "--hard", "dfe01b9")  # November 2026: every start ran git pull

    window = open_office(installed, person, 8120)
    assert QUEUE in page(window)
    said = close(window)
    assert "Getting the newest version" in said and not COMPLAINTS.search(said)
    assert git(installed, "describe", "--tags") == newest

    window = open_office(installed, person, 8120)
    assert QUEUE in page(window)
    said = close(window)
    assert "Checking for a new release" in said and not COMPLAINTS.search(said)


@pytest.mark.skipif(bool(PUBLISHED), reason="0.9.0 and older don't say that they are old")
def test_an_office_left_open_during_an_update_is_pointed_out(origin, newest, person):
    installed = copy_of(origin, "v0.9.0", Path(person["HOME"]) / "rens office")
    old = open_office(installed, person, 8130)
    old.wait_for("Update now")
    old.press(NO)
    page(old)

    second = open_office(installed, person, 8130)
    second.wait_for("Update now")
    second.press(YES)
    said = second.finish(SETTING_UP)
    print(said)
    assert f"Updated to {newest}" in said and "An older version of the office is still open: http://127.0.0.1:8130" in said
    assert not COMPLAINTS.search(said)
    assert (Path(person["HOME"]) / ".local/bin" / OPENED).read_text().split()[-1].startswith("http://127.0.0.1:8130/?newer=")
    close(old)

    window = open_office(installed, person, 8130)
    page(window)
    assert not COMPLAINTS.search(close(window))


def try_shortcut(place: str, person: dict) -> None:
    """Opens the shortcut in this folder on Windows, looks at the page of the office it starts, and ends that."""
    # A shortcut that is not there opens a message, which waits for somebody to close it.
    subprocess.run(["cmd.exe", "/c", "start", "", str(Path(person["HOME"]) / place / "Rens Office.lnk")], env=person,
                   check=True, timeout=30)
    deadline = time.monotonic() + 60
    while True:
        try:
            with urllib.request.urlopen("http://127.0.0.1:8000", timeout=5) as answer:
                assert QUEUE in answer.read().decode()
                break
        except OSError:
            assert time.monotonic() < deadline, "the shortcut opened no office"
            time.sleep(0.5)
    ask = ("Get-CimInstance Win32_Process -Filter \"Name='cmd.exe'\" | Where-Object CommandLine -like '*Rens Office.bat*' | "
           "ForEach-Object { $_.CommandLine; taskkill /F /T /PID $_.ProcessId }")
    ended = subprocess.run(["powershell.exe", "-NoProfile", "-Command", ask], capture_output=True, text=True, errors="replace")
    print(ended.stdout, ended.stderr)
    assert "Rens Office.bat" in ended.stdout


@pytest.mark.skipif(WINDOWS and not os.environ.get("CI"), reason="puts its shortcut on this computer's real desktop")
def test_the_installer_needs_nothing_but_git(origin, newest, person, tmp_path):
    folder = Path(person["HOME"]) / "rens-office"
    (Path(person["HOME"]) / ".local/bin" / SIGNED_IN).unlink()
    person |= {"RENS_OFFICE_REPO": origin}
    if WINDOWS:
        command = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
                   f"Get-Content -Raw '{ROOT / 'install.ps1'}' | Invoke-Expression"]
    else:
        command = ["sh", "-c", f"cat '{ROOT / 'install.sh'}' | sh"]

    window = Terminal(command, cwd=tmp_path, env=person)
    assert QUEUE in page(window)
    said = close(window)
    assert f"Release {newest}" in said and "Sign in to Claude" in said and "Signed in." in said
    assert not COMPLAINTS.search(said)

    if WINDOWS:
        try_shortcut("Desktop", person)
        try_shortcut(START_MENU, person)
        # The other way to one, for a copy that was cloned by hand.
        (Path(person["HOME"]) / "Desktop/Rens Office.lnk").unlink()
        subprocess.run(["cmd.exe", "/c", str(folder / "Add desktop shortcut.bat")], env=person, check=True, timeout=60,
                       stdin=subprocess.DEVNULL)
        try_shortcut("Desktop", person)
    elif sys.platform == "darwin":
        assert str(folder / LAUNCHER) in (Path(person["HOME"]) / "Desktop/Rens Office.command").read_text()
    else:
        apps = Path(person.get("XDG_DATA_HOME") or Path(person["HOME"]) / ".local/share") / "applications"
        assert f'Exec="{folder / LAUNCHER}"' in (apps / "rens-office.desktop").read_text()
