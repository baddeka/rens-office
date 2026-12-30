import json
import os
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest

from reviewer import claude_code


@pytest.fixture(autouse=True)
def no_real_claude(monkeypatch):
    """A test that forgets the fake Claude fails, instead of spending the limits of whoever runs it."""
    monkeypatch.setattr(claude_code, "CLAUDE_BIN", "no-real-claude-in-tests")
    monkeypatch.setenv("CLAUDE_BIN", "no-real-claude-in-tests")  # for an office started as a program of its own


def git(repo, *args):
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "test@example.com")
    git(tmp_path, "config", "user.name", "Test")
    return tmp_path


# Commands for a project's checks. A shell runs them, and sh and Windows' cmd have little in common but Python.


def python(code):
    assert '"' not in code
    return f'"{sys.executable}" -c "{code}"'


def touch(path):
    return python(f"open({str(path)!r}, 'w').close()")


def with_a_child(pid_file, then="child.wait()", new_session=False):
    """Says "started", starts a process of its own, writes down its number, and goes on with `then`."""
    child = "[sys.executable, '-c', 'import time; time.sleep(30)']"
    return python(f"import subprocess, sys, time; print('started', flush=True); "
                  f"child = subprocess.Popen({child}, start_new_session={new_session}); "
                  f"open({str(pid_file)!r}, 'w').write(str(child.pid)); {then}")


def checks_file(*commands):
    """A project's .ai-review.toml with these checks."""
    return f"checks = {json.dumps(commands)}\n"


class FakeClient:
    """Stands in for anthropic.Anthropic and records the request it receives."""

    def __init__(self, parsed_output=None, stop_reason="end_turn", model="claude-opus-5-5"):
        self.message = SimpleNamespace(
            parsed_output=parsed_output, stop_reason=stop_reason, model=model
        )
        self.requests = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=self._stream))

    @contextmanager
    def _stream(self, **kwargs):
        self.requests.append(kwargs)
        yield SimpleNamespace(get_final_message=lambda: self.message)


def process_gone(pid, timeout=5.0):
    """Waits until a process has exited; True when it did within the timeout."""
    if os.name == "nt":
        return _gone_on_windows(pid, timeout)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        # A killed child stays a zombie until something reaps it; for these tests it is gone.
        try:
            state = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[-1].split()[0]
        except (FileNotFoundError, ProcessLookupError):
            state = None  # reaped just now (the next check sees it), or a system without /proc
        if state == "Z":
            return True
        time.sleep(0.05)
    return False


def _gone_on_windows(pid, timeout):
    """os.kill() ends a process there, whatever the signal, so the process itself is waited for."""
    import ctypes

    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.OpenProcess.restype = ctypes.c_void_p
    kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    process = kernel32.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
    if not process:
        return True
    try:
        return kernel32.WaitForSingleObject(process, int(timeout * 1000)) == 0
    finally:
        kernel32.CloseHandle(process)


def wait_for_file(path, timeout=10.0):
    """Waits until a file has content: it exists, empty, for a moment before it is written."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.exists() and (text := path.read_text()):
            return text
        time.sleep(0.05)
    return path.read_text()
