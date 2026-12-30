"""A terminal window for the tests: a program runs in it, and a test reads what it shows and presses keys."""

import os
import re
import select
import subprocess
import threading
import time

WINDOWS = os.name == "nt"

# What a terminal is told besides the text: titles, colors, where the cursor goes.
SKIP = re.compile(r"\x1b\[(\d*)C")  # Windows writes some spaces as "go n to the right"
CONTROL = re.compile(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[[0-?]*[ -/]*[@-~]|\x1b[ -/]*[0-~]|[\r\x07]")


class Terminal:
    def __init__(self, command, cwd, env=None):
        env = {**(os.environ if env is None else env), "TERM": "xterm"}
        self._written = []
        self._closed = False
        if WINDOWS:
            from winpty import PtyProcess

            # Wide enough that no line of the launchers wraps.
            self._window = PtyProcess.spawn([str(part) for part in command], cwd=str(cwd), env=env, dimensions=(60, 250))
            self.pid = self._window.pid
        else:
            import fcntl
            import pty
            import termios

            self._fd, inside = pty.openpty()
            self._program = subprocess.Popen(
                command, cwd=cwd, env=env, stdin=inside, stdout=inside, stderr=inside, start_new_session=True,
                preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0),  # so closing the window reaches it
            )
            os.close(inside)
            self.pid = self._program.pid
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()

    def _read(self):
        while not self._closed:
            try:
                if WINDOWS:
                    self._written.append(self._window.read(4096))
                elif select.select([self._fd], [], [], 0.1)[0]:
                    part = os.read(self._fd, 4096)
                    if not part:
                        return
                    self._written.append(part.decode("utf-8", "replace"))
            except (EOFError, OSError):
                return  # the program has ended

    @property
    def shown(self) -> str:
        return CONTROL.sub("", SKIP.sub(lambda go: " " * int(go[1] or 1), "".join(self._written)))

    @property
    def running(self) -> bool:
        return self._window.isalive() if WINDOWS else self._program.poll() is None

    def wait_for(self, text: str, seconds: float = 60) -> str:
        """Everything shown so far, once `text` is among it."""
        return self._until(lambda: text in self.shown, f"{text!r} to show up", seconds)

    def finish(self, seconds: float = 60) -> str:
        """Everything shown, once the program has ended."""
        self._until(lambda: not self.running, "the program to end", seconds)
        self._last_words()
        return self.shown

    def _last_words(self):
        """Waits for what an ended program still had to show; on Windows its window stays open and says nothing more."""
        seen = None
        while self._reader.is_alive() and seen != len(self._written):
            seen = len(self._written)
            time.sleep(0.5)

    def _until(self, done, what: str, seconds: float) -> str:
        deadline = time.monotonic() + seconds
        while not done():
            ended = not self.running
            if ended:
                self._last_words()
            if not done() and (ended or time.monotonic() > deadline):
                raise AssertionError(f"waited for {what}; the window shows:\n{self.shown}")
            time.sleep(0.05)
        return self.shown

    def press(self, keys: str) -> None:
        """Types into the window; "\\r" is Enter."""
        if WINDOWS:
            self._window.write(keys)
        else:
            os.write(self._fd, keys.encode())

    def close(self) -> None:
        """Closes the window, like the cross in its corner: what still runs in it is told to end."""
        if self._closed:
            return
        self._closed = True
        if WINDOWS:
            self._window.close(force=True)
            self._window.pty = None  # the console itself goes with it
            return
        self._reader.join()
        os.close(self._fd)
        try:
            self._program.wait(20)
        except subprocess.TimeoutExpired:
            self._program.kill()
            self._program.wait()
            raise AssertionError(f"the program outlived its window, which showed:\n{self.shown}") from None
