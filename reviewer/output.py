"""What the office's programs print: UTF-8, wherever it goes."""

import contextlib
import os
import sys


def speak_utf8() -> None:
    """Call it first in a program: what it prints is UTF-8, and so is what the Python programs it starts print.

    On Windows only a window gets every letter. A pipe or a file gets the system's own encoding, cp1251 on a
    Russian one: an agent, which reads UTF-8, sees noise there, and a letter the encoding lacks ends the program.
    """
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(AttributeError):  # no stream at all, or one that somebody put in its place
            stream.reconfigure(encoding="utf-8", errors="replace")
    if os.name == "nt":
        os.environ.setdefault("PYTHONIOENCODING", "utf-8")
