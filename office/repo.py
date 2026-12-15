"""The project's git repository: the office commits the work there, under the user's own git name."""

from __future__ import annotations

import sys
from pathlib import Path

from reviewer import context

from .memory import OFFICE_DIR

# Caches and dependency folders: never worth reviewing or committing. They go in the repository's
# local exclude file, which is not part of the project.
LOCAL_EXCLUDES = [
    "__pycache__/", "*.pyc", ".pytest_cache/", ".mypy_cache/", ".ruff_cache/",
    "node_modules/", ".venv/", "venv/", ".DS_Store", ".rens-office/", ".taste-skill/",
]

# The name the office commits under where git has no user name and email set up.
OFFICE_GIT_IDENTITY = ["-c", "user.name=Rens Office", "-c", "user.email=office@localhost"]


class Repo:
    """The project's repository, and the `shot` tool the agents run in it."""

    def _git(self, *args: str) -> str:
        return context.run_git(self.workspace, *args).strip()

    def _ensure_repo(self) -> None:
        self.workspace.mkdir(parents=True, exist_ok=True)
        if not (self.workspace / ".git").exists():
            self._git("init", "-q")
        git_dir = self.workspace / ".git"
        if git_dir.is_dir():
            exclude = git_dir / "info" / "exclude"
            exclude.parent.mkdir(parents=True, exist_ok=True)
            current = exclude.read_text().splitlines() if exclude.exists() else []
            missing = [pattern for pattern in LOCAL_EXCLUDES if pattern not in current]
            if missing:
                with exclude.open("a") as f:
                    f.write("\n# Rens Office: caches are never worth reviewing\n" + "\n".join(missing) + "\n")
        self._keep(self._write_launchers)

    def _write_launchers(self) -> None:
        """Puts the `shot` tool where an agent in this project can run it, whatever is on its PATH."""
        python = Path(sys.executable).as_posix()
        tool = (Path(__file__).parent / "shot.py").as_posix()
        folder = self.workspace / OFFICE_DIR
        folder.mkdir(parents=True, exist_ok=True)
        usage = "a look at a page. Usage: sh .rens-office/shot <file, folder or address> [steps]"
        (folder / "shot").write_text(f'#!/bin/sh\n# Rens Office: {usage}\nexec "{python}" "{tool}" "$@"\n', encoding="utf-8")
        (folder / "shot.cmd").write_text(f'@rem Rens Office: {usage}\r\n@"{python}" "{tool}" %*\r\n', encoding="utf-8")

    def _commit(self, message: str) -> str:
        self._git("add", "-A")
        self._git(*self._identity(), "commit", "-q", "--allow-empty", "-m", message)
        return self._git("rev-parse", "HEAD")

    def _identity(self) -> list[str]:
        """Commits go out under the user's git name, so GitHub credits them; else under the office's."""
        try:
            name, email = self._git("config", "user.name"), self._git("config", "user.email")
        except context.ContextError:  # git exits with 1 for a setting that is not there
            return OFFICE_GIT_IDENTITY
        return [] if name and email else OFFICE_GIT_IDENTITY
