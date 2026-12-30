"""What is different on Windows. The first tests run anywhere, the others only on Windows itself."""

import locale
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from reviewer import processes
from reviewer.claude_code import claude_command
from reviewer.context import run_check

on_windows = pytest.mark.skipif(os.name != "nt", reason="only Windows does this")

REPO = Path(__file__).parents[1]
SLEEP = [sys.executable, "-c", "import time; time.sleep(60)"]
LETTERS = "Купить \u2192 \U0001f680"  # no Windows encoding has them all
SAYS = f"print({LETTERS!a})"
# Starts a program that leaves another one behind, and prints the number of that one.
LEAVES = f"import subprocess; print(subprocess.Popen({SLEEP!r}, stdout=subprocess.DEVNULL).pid, flush=True)"

# What npm writes for a program, and what it and pnpm write for a script.
SHIMS = {
    "exe": '"%dp0%\\node_modules\\@anthropic-ai\\claude-code\\bin\\claude.exe"   %*\r\n',
    "js": 'title %COMSPEC% & "%_prog%"  "%dp0%\\node_modules\\@anthropic-ai\\claude-code\\cli.js" %*\r\n',
    "pnpm": '@IF EXIST "%~dp0\\node.exe" (\r\n  "%~dp0\\node.exe"  "%~dp0\\node_modules\\@anthropic-ai\\claude-code\\cli.js" %*\r\n)',
}


@pytest.mark.parametrize("shim", SHIMS)
def test_npms_claude_is_started_without_cmd(tmp_path, shim):
    package = tmp_path / "node_modules" / "@anthropic-ai" / "claude-code"
    (package / "bin").mkdir(parents=True)
    (package / "bin" / "claude.exe").touch()
    (package / "cli.js").touch()
    (tmp_path / "node.exe").touch()
    launcher = tmp_path / "claude.cmd"
    launcher.write_text("@ECHO off\r\n" + SHIMS[shim])
    launcher.chmod(0o755)

    started = [Path(part) for part in claude_command(str(launcher))]

    script = [tmp_path / "node.exe", package / "cli.js"]
    assert started == ([package / "bin" / "claude.exe"] if shim == "exe" else script)


def test_a_claude_cmd_of_another_kind_is_started_as_it_is(tmp_path):
    launcher = tmp_path / "claude.cmd"
    launcher.write_text("@wsl claude %*")
    launcher.chmod(0o755)

    assert claude_command(str(launcher)) == [str(launcher)]


def test_what_the_programs_print_is_utf8_in_a_pipe_too():
    env = {**os.environ, "PYTHONIOENCODING": "cp1252"}  # what an English Windows does without being asked
    program = f"from reviewer.output import speak_utf8; speak_utf8(); {SAYS}"

    said = subprocess.run([sys.executable, "-c", program], cwd=REPO, env=env, capture_output=True, check=True)

    assert said.stdout.decode().strip() == LETTERS


@on_windows
def test_so_is_what_the_agents_python_programs_print():
    env = {name: value for name, value in os.environ.items() if name != "PYTHONIOENCODING"}
    program = f"from reviewer.output import speak_utf8; speak_utf8(); import subprocess, sys; subprocess.run([sys.executable, '-c', {SAYS!r}])"

    said = subprocess.run([sys.executable, "-c", program], cwd=REPO, env=env, capture_output=True, check=True)

    assert said.stdout.decode().strip() == LETTERS


def test_a_check_may_print_in_the_systems_own_encoding(tmp_path, monkeypatch):
    monkeypatch.setattr(locale, "getencoding", lambda: "cp1251")
    printed = "ошибка в cp1251\r\n".encode("cp1251") + "ошибка в UTF-8\n".encode()
    (tmp_path / "check.py").write_text(f"import sys; sys.stdout.buffer.write({printed!r})")

    assert run_check(f'"{sys.executable}" check.py', tmp_path).output == "ошибка в cp1251\nошибка в UTF-8\n"


def ended(pid: int, timeout: float = 5) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        listed = subprocess.run(["tasklist", "/FI", f"PID eq {pid}"], capture_output=True, text=True, errors="replace")
        if str(pid) not in listed.stdout:
            return True
        time.sleep(0.1)
    return False


@on_windows
def test_what_a_check_leaves_running_ends_with_it(tmp_path):
    check = run_check(subprocess.list2cmdline([sys.executable, "-c", LEAVES]), tmp_path)

    assert check.passed and ended(int(check.output))


@on_windows
def test_everything_ends_when_a_program_is_stopped():
    proc = processes.start([sys.executable, "-c", LEAVES + "; input()"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    left = int(proc.stdout.readline())

    processes.kill_tree(proc)

    assert proc.wait(5) == 1 and ended(left)
    processes.over(proc)


@on_windows
def test_nothing_outlives_a_killed_program():
    program = f"from reviewer import processes; print(processes.start({SLEEP!r}).pid, flush=True); input()"
    office = subprocess.Popen([sys.executable, "-c", program], cwd=REPO, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    started = int(office.stdout.readline())

    office.kill()

    assert ended(started)
