"""Starting a command, and ending it together with everything it started."""

from __future__ import annotations

import contextlib
import os
import secrets
import signal
import subprocess
import sys
import threading
import time

# How long the guard lets a process end by itself before it is killed outright.
GUARD_GRACE_SECONDS = 5
# The same for a server somebody forgot to stop.
STRAY_GRACE_SECONDS = 2
# In the environment of everything a started process starts itself, however far it moves away from it.
MARK = "RENS_OFFICE_PROCESS"

ON_WINDOWS = os.name == "nt"

_guard: subprocess.Popen | None = None
_guard_lock = threading.Lock()


def start(command: str | list[str], env: dict | None = None, **options) -> subprocess.Popen:
    """Starts a process with a group of its own, which does not outlive this program.

    A program that crashes or is killed outright gets no chance to end what it started, and an agent
    left alone would go on editing files and using up the user's limits. So a guard runs beside this
    program, hears what is running, and ends what is left once the program is gone. Windows does that
    by itself for what is in a job.
    """
    if ON_WINDOWS:
        from .windows import Job

        proc = subprocess.Popen(command, env=env, **options)
        proc.job = Job(proc)
        return proc
    mark = secrets.token_hex(8)
    env = {**(os.environ if env is None else env), MARK: mark}
    proc = subprocess.Popen(command, start_new_session=True, env=env, **options)
    proc.mark = mark
    _tell_guard(f"+{proc.pid} {mark}")
    return proc


def over(proc: subprocess.Popen) -> None:
    """Call it when `proc` has ended: ends what it left running, like a server an agent started to
    try it out, which would hold its port; and the guard forgets `proc`, whose number is free now."""
    if proc.poll() is None:
        return
    if ON_WINDOWS:
        proc.job.close()
    else:
        _end_strays(proc.mark)
        _tell_guard(f"-{proc.mark}")


def _end_strays(mark: str) -> None:
    for how in (signal.SIGTERM, signal.SIGKILL):
        strays = _marked(mark)
        for pid in strays:
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.kill(pid, how)
        deadline = time.monotonic() + STRAY_GRACE_SECONDS
        while strays and time.monotonic() < deadline:
            time.sleep(0.05)
            strays = _marked(mark)
        if not strays:
            return


def _marked(mark: str) -> list[int]:
    """The running processes with `mark` in their environment. A Mac hides it for its own programs."""
    entry = f"{MARK}={mark}"
    if not os.path.exists("/proc/self/environ"):  # a Mac
        ps = ["ps", "-A", "-E", "-ww", "-o", "pid=,command="]
        shown = subprocess.run(ps, capture_output=True, errors="replace", check=False)
        return [int(line.split()[0]) for line in shown.stdout.splitlines() if entry in line]
    found = []
    for name in filter(str.isdigit, os.listdir("/proc")):
        with contextlib.suppress(OSError):  # another user's process, or one that is gone by now
            with open(f"/proc/{name}/environ", "rb") as environ:
                if entry.encode() in environ.read():
                    found.append(int(name))
    return found


def _tell_guard(what: str) -> None:
    global _guard
    with _guard_lock:
        for _ in range(2):  # a guard that was killed is replaced
            try:
                if _guard is None:
                    _guard = subprocess.Popen(
                        [sys.executable, "-I", __file__, str(GUARD_GRACE_SECONDS)],
                        bufsize=0,
                        stdin=subprocess.PIPE,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        start_new_session=True,  # out of reach of the terminal's Ctrl+C
                        # Nobody's stray, also when an agent works on a program that uses this module.
                        env={**os.environ, MARK: ""},
                    )
                _guard.stdin.write(f"{what}\n".encode())
                return
            except OSError:
                _guard = None


def _stand_guard(grace: float) -> None:
    """The guard itself. Its input ends when the program that started it does, however that happens."""
    running = {}
    for line in sys.stdin:
        if line[0] == "+":
            pid, mark = line[1:].split()
            running[mark] = int(pid)
        else:
            running.pop(line[1:].strip(), None)
    for pid in running.values():
        _end(pid)
    deadline = time.monotonic() + grace
    while time.monotonic() < deadline and any(_lives(pid) for pid in running.values()):
        time.sleep(0.1)
    for mark, pid in running.items():
        _end(pid, force=True)
        _end_strays(mark)


def kill_tree(proc: subprocess.Popen, force: bool = False) -> None:
    """Ends `proc`, started with start(), and every process it started.

    Killing only the process itself would leave its children running: a test server keeps
    its port, a build keeps the CPU busy.
    """
    if ON_WINDOWS:
        proc.job.end()  # it knows no milder way
    else:
        _end(proc.pid, force)


def _end(pid: int, force: bool = False) -> None:
    try:
        os.killpg(pid, signal.SIGKILL if force else signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        pass  # everything in the group has already exited; a Mac refuses while that has not been noticed


def _lives(pid: int) -> bool:
    try:
        os.killpg(pid, 0)
    except (ProcessLookupError, PermissionError):
        return False
    return True


def end_tree(proc: subprocess.Popen, grace: float) -> None:
    """Asks `proc`'s tree to end, gives it `grace` seconds, then kills whatever is left of it.

    The kill goes to the whole group even when `proc` itself exited in time: a child that
    ignored the request would otherwise live on. The group's id stays taken while any member lives.
    """
    kill_tree(proc)
    try:
        proc.wait(timeout=grace)
    except subprocess.TimeoutExpired:
        pass
    kill_tree(proc, force=True)
    proc.wait()


if __name__ == "__main__":
    _stand_guard(float(sys.argv[1]))
