"""The projects: a folder each, kept in one projects folder, and the one the office has open."""

from __future__ import annotations

import contextlib
import json
import os
import queue
import threading
from collections.abc import Callable
from pathlib import Path

from .agents import Office
from .core import Busy
from .i18n import LANGUAGES, t
from .looks import ROOM_SETTING, clean_looks, clean_room, load_looks, load_room
from .looks import SETTING as LOOKS_SETTING
from .memory import STATE_FILE, safe_folder_name
from .repo import LOCAL_EXCLUDES
from .settings import save_setting

# Statuses in which an agent is doing something a project switch would cut short.
BUSY_STATUSES = {"working", "reviewing", "thinking"}

# A folder without git that holds more than this is not taken for a project.
MANY_FILES, MANY_BYTES = 10_000, 2 * 1024**3


def default_projects_dir() -> Path:
    documents = Path.home() / "Documents"
    return (documents if documents.is_dir() else Path.home()) / "Rens Projects"


class Projects:
    """The project list and the one open project; the office works on one project at a time."""

    def __init__(
        self, root: Path, open_office: Callable[[Path, str], Office], lang: str | None = None, settings_file: Path | None = None
    ):
        self.root = root
        self._open_office = open_office  # (folder, language) -> the office for that project
        self.lang = lang or "en"
        self._lang_chosen = lang is not None  # until then, the first browser to come says which one
        self.settings_file = settings_file  # where the chosen language is kept
        self.office: Office | None = None
        # The subscription limits are the account's, not a project's: they carry over a switch.
        self._limits: list[dict] | None = None
        self._lock = threading.RLock()
        # Pages showing the project list; they reload when a project opens.
        self._waiting: list[queue.Queue] = []

    def snapshot(self) -> dict:
        with self._lock:
            office = self.office
            limits = self._limits
        if office is not None:
            return office.snapshot()
        return {
            "project": None,
            "projects": self.list(),
            "projects_dir": str(self.root),
            "lang": self.lang,
            "limits": limits,
        }

    def list(self) -> list[dict]:
        """The projects in the projects folder, the most recently used first."""
        if not self.root.is_dir():
            return []
        found = [_describe(folder) for folder in self.root.iterdir() if folder.is_dir() and not folder.name.startswith(".")]
        return sorted(found, key=lambda project: project["updated"], reverse=True)

    def create(self, name: str) -> None:
        name = safe_folder_name(name)
        if not name:
            raise ValueError(t(self.lang, "empty_project_name"))
        folder = self.root / name
        if folder.exists():
            raise ValueError(t(self.lang, "project_exists", name=folder.name))
        self.open(folder, new=True)

    def open(self, folder: Path | str, new: bool = False) -> None:
        """Opens the project in `folder`. A folder that is not there is made only for a `new` project:
        otherwise the path has a slip in it, and an empty project there would look like lost work."""
        try:
            path = Path(folder).expanduser()
            # A bare name is a project in the projects folder, never one where the server happens to run.
            folder = (path if path.is_absolute() else self.root / path).resolve()
        except (OSError, RuntimeError, ValueError):  # "~nobody", or a character that no path can have
            raise ValueError(t(self.lang, "no_such_folder", folder=folder)) from None
        self._check_folder(folder, new)
        with self._lock:
            self._release(check_busy=True)
            office = self._open_office(folder, self.lang)
            if self._limits:
                office.limits = self._limits
            self.office = office
            waiting = list(self._waiting)
        if not office.limits:
            office.refresh_limits()
        for q in waiting:
            q.put({"type": "reload"})

    def close(self) -> None:
        """Back to the project list."""
        with self._lock:
            self._release(check_busy=True)

    def shutdown(self) -> None:
        """The office itself stops. Its pages must not load again now, with nothing there to answer:
        left alone, they say that the connection is lost and go on when the office is back."""
        with self._lock:
            self._release(check_busy=False, reload=False)

    def set_language(self, lang: str) -> None:
        if lang not in LANGUAGES:
            raise ValueError(t(self.lang, "unknown_language"))
        with self._lock:
            self.lang, self._lang_chosen = lang, True
            office = self.office
        if office is not None:
            office.set_language(lang)
        if self.settings_file is not None:
            try:
                save_setting(self.settings_file, "lang", lang)  # the next start opens in it
            except OSError:
                pass

    def greet(self, languages: str) -> None:
        """The very first start opens in the browser's language, from its Accept-Language header, if
        the office speaks it: its first windows cover the buttons that switch the language."""
        if self._lang_chosen:
            return
        codes = [wanted.strip()[:2].lower() for wanted in languages.split(",")]  # the one liked most comes first
        if spoken := next((code for code in codes if code in LANGUAGES), None):
            self.set_language(spoken)

    def looks(self) -> dict:
        """How the agents look; `first_time` until the user has picked once, so the page asks."""
        looks = load_looks(self.settings_file)
        return {"looks": looks, "first_time": looks is None}

    def set_looks(self, value) -> dict:
        try:
            looks = clean_looks(value)
        except ValueError:
            raise ValueError(t(self.lang, "bad_looks")) from None
        if self.settings_file is not None:
            try:
                save_setting(self.settings_file, LOOKS_SETTING, looks)
            except OSError as e:
                raise ValueError(t(self.lang, "looks_not_saved", error=e.strerror or e)) from None
        return {"looks": looks, "first_time": False}

    def room(self) -> dict:
        """How the room is decorated; `first_time` until the user has decorated it once."""
        room = load_room(self.settings_file)
        return {"room": room, "first_time": room is None}

    def set_room(self, value) -> dict:
        try:
            room = clean_room(value)
        except ValueError:
            raise ValueError(t(self.lang, "bad_room")) from None
        if self.settings_file is not None:
            try:
                save_setting(self.settings_file, ROOM_SETTING, room)
            except OSError as e:
                raise ValueError(t(self.lang, "looks_not_saved", error=e.strerror or e)) from None
        return {"room": room, "first_time": False}

    def wait_for_project(self) -> queue.Queue:
        q: queue.Queue = queue.Queue()
        with self._lock:
            self._waiting.append(q)
        return q

    def stop_waiting(self, q: queue.Queue) -> None:
        with self._lock:
            if q in self._waiting:
                self._waiting.remove(q)

    def _release(self, check_busy: bool, reload: bool = True) -> None:
        office = self.office
        if office is None:
            return
        if check_busy and any(agent["status"] in BUSY_STATUSES for agent in office.snapshot()["agents"].values()):
            raise Busy(t(self.lang, "busy_switch"))
        self._limits = office.limits or self._limits
        office.close(reload)
        self.office = None

    def _check_folder(self, folder: Path, new: bool) -> None:
        # The office commits everything in a project, so a folder that holds far more than one
        # project (a drive, the home folder, the projects folder itself) must never become one.
        home = Path.home().resolve()
        if folder == Path(folder.anchor) or folder == home or folder in home.parents or folder == self.root.resolve():
            raise ValueError(t(self.lang, "unsafe_project", folder=str(folder)))
        if os.path.isdir(folder):
            if not (folder / ".git").exists() and _holds_too_much(folder):
                raise ValueError(t(self.lang, "folder_too_big", folder=folder, files=f"{MANY_FILES:,}", gb=MANY_BYTES >> 30))
            return
        if os.path.exists(folder):
            raise ValueError(t(self.lang, "not_a_folder", folder=str(folder)))
        if not new:
            raise ValueError(t(self.lang, "no_such_folder", folder=str(folder)))


def _holds_too_much(folder: Path) -> bool:
    """Whether a folder without git is more likely the Downloads or a drive's folder of everything
    than a project. Opening it would copy all of that into git."""
    files = size = 0
    for where, folders, names in os.walk(folder):
        folders[:] = [name for name in folders if f"{name}/" not in LOCAL_EXCLUDES]
        files += len(names)
        for name in names:
            with contextlib.suppress(OSError):
                size += os.lstat(os.path.join(where, name)).st_size
        if files > MANY_FILES or size > MANY_BYTES:
            return True
    return False


def _describe(folder: Path) -> dict:
    """A project as the list shows it: its name, when it was last used, and where it stands."""
    state = folder / STATE_FILE
    try:
        saved = json.loads(state.read_text(encoding="utf-8"))
        updated = state.stat().st_mtime
    except (OSError, ValueError):
        saved, updated = None, folder.stat().st_mtime
    saved = saved if isinstance(saved, dict) else {}
    history = [
        done for done in saved.get("history") or []
        if isinstance(done, dict) and isinstance(done.get("title"), str) and not done.get("undone")
    ]
    task = saved.get("task_title")
    return {
        "name": folder.name,
        "path": str(folder),
        "updated": updated,
        "task": task if isinstance(task, str) else None,
        "done": len(history),
        "last_done": history[-1]["title"] if history else None,
    }
