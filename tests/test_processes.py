"""Nothing the office started outlives it, however the office ends."""

import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from office import eyes
from reviewer.claude_code import ClaudeCodeRun
from reviewer.context import run_check

from .conftest import process_gone, wait_for_file
from .test_office import fake_claude  # noqa: F401 (a fixture)

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="ends processes by signals")

REPO = Path(__file__).parents[1]
# A program that starts three commands and names them: one goes on, one ignores being asked to end,
# and one is over as far as the program knows.
PROGRAM = """
import json, subprocess, sys, time
from reviewer import processes
processes.GUARD_GRACE_SECONDS = 0.5
wait = "import time; time.sleep(60)"
stubborn = "import signal; signal.signal(signal.SIGTERM, signal.SIG_IGN); print('ready', flush=True); " + wait
going = processes.start([sys.executable, "-c", wait])
hard = processes.start([sys.executable, "-c", stubborn], stdout=subprocess.PIPE)
hard.stdout.readline()
done = processes.start([sys.executable, "-c", wait])
processes._tell_guard(f"-{done.mark}")
print(json.dumps([going.pid, hard.pid, done.pid, processes._guard.pid]), flush=True)
time.sleep(60)
"""

OFFICE = """
import sys
from pathlib import Path
from office.agents import Office
office = Office(Path(sys.argv[1]), look=False)
office.start_task("x")
try:
    office.wait_idle(60)
finally:
    office.shutdown()
"""


def test_what_a_killed_program_started_ends_with_it():
    program = subprocess.Popen([sys.executable, "-c", PROGRAM], cwd=REPO, stdout=subprocess.PIPE, text=True)
    going, hard, done, guard = json.loads(program.stdout.readline())
    try:
        program.kill()
        program.wait()

        assert process_gone(going) and process_gone(hard)
        assert process_gone(guard)  # its work is done
        os.kill(done, 0)  # let go of, so the number could be another program's by now
    finally:
        os.killpg(done, signal.SIGKILL)


@pytest.mark.parametrize("way", ["Ctrl+C", "killed"])
def test_an_agent_does_not_outlive_the_office(fake_claude, tmp_path, monkeypatch, way):  # noqa: F811
    monkeypatch.setenv("FAKE_CLAUDE_HANG", str(tmp_path / "pid"))
    office = subprocess.Popen([sys.executable, "-c", OFFICE, tmp_path / "ws"], cwd=REPO, stderr=subprocess.DEVNULL)
    try:
        agent = int(wait_for_file(tmp_path / "pid"))
        office.send_signal(signal.SIGINT if way == "Ctrl+C" else signal.SIGKILL)

        assert process_gone(agent)
        office.wait(10)
    finally:
        office.kill()


def test_a_server_an_agent_forgot_ends_with_the_agent(fake_claude, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setenv("FAKE_CLAUDE_LEAVES", str(tmp_path / "pid"))

    began = time.monotonic()
    ClaudeCodeRun("hi", cwd=tmp_path, tools=[]).run()

    assert time.monotonic() - began < 30  # not as long as the server, which holds the run's output open
    assert process_gone(int((tmp_path / "pid").read_text()), timeout=0.2)


def test_a_server_a_check_forgot_ends_with_the_check(tmp_path):
    server = "import subprocess, sys; print(subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']," \
             " start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).pid)"

    check = run_check(f'"{sys.executable}" -c "{server}"', tmp_path)

    assert check.passed and process_gone(int(check.output), timeout=0.2)


def test_the_agents_get_no_background_commands(fake_claude, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setenv("CLAUDE_CODE_DISABLE_BACKGROUND_TASKS", "0")

    ClaudeCodeRun("hi", cwd=tmp_path, tools=[]).run()

    assert fake_claude()[-1]["background"] is False


def test_the_guard_hears_about_everything_the_office_starts(fake_claude, tmp_path, monkeypatch):  # noqa: F811
    told = []
    monkeypatch.setattr("reviewer.processes._tell_guard", told.append)

    run_check("true", tmp_path)
    with pytest.raises(Exception, match="could not start|exited as soon"):
        eyes._Chrome(shutil.which("true"))
    ClaudeCodeRun("hi", cwd=tmp_path, tools=[]).run()

    assert [line[0] for line in told] == ["+", "-"] * 3
    assert all(told[n].split()[1] == told[n + 1][1:] for n in (0, 2, 4))


def test_a_guard_that_was_killed_is_replaced():
    from reviewer import processes

    first = processes.start(["true"])
    first.wait()
    processes._guard.kill()
    processes._guard.wait()

    processes.over(first)

    assert processes._guard.poll() is None
