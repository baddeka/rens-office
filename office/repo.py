"""The project's git repository: the office commits the work there, under the user's own git name."""

from __future__ import annotations

import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

from reviewer import context

from .memory import OFFICE_DIR

# What never belongs in a commit: caches, dependency folders and the office's own files; secrets; and
# "nul", which a command meant for Windows leaves behind as a file that git there can't read. They go
# in the repository's local exclude file, which is not part of the project.
LOCAL_EXCLUDES = [
    "__pycache__/", "*.pyc", ".pytest_cache/", ".mypy_cache/", ".ruff_cache/",
    "node_modules/", ".venv/", "venv/", ".DS_Store", ".rens-office/", ".taste-skill/",
    ".env", ".env.local", ".env.*.local", "nul",
]

# Runs the project's pre-commit hook, if it has one, in the shell that git itself runs hooks in.
RUN_HOOK = '!hook="$(git rev-parse --git-path hooks/pre-commit)"; if [ -x "$hook" ]; then "$hook" 1>&2; fi'

# How long to wait before each new try of a git command that met another one's lock, in seconds.
LOCK_WAITS = (0.1, 0.2, 0.4, 0.8, 1.5)

# The name the office commits under where git has no user name and email set up.
OFFICE_GIT_IDENTITY = ["-c", "user.name=Rens Office", "-c", "user.email=office@localhost"]


class HookRefused(ValueError):
    """The project's own pre-commit hook did not let accepted work through; `said` is why."""

    def __init__(self, message: str, said: str):
        super().__init__(message)
        self.said = said


class Repo:
    """The project's repository, and the `shot` tool the agents run in it."""

    def _git(self, *args: str, env: dict[str, str] | None = None) -> str:
        """Runs git in the project. An editor or an agent may be using git there too, and it lets
        nobody else in for a moment, so a command that met such a lock is tried again."""
        if not self.workspace.is_dir():
            raise context.ContextError(self._t("folder_gone", folder=self.workspace))
        for wait in (*LOCK_WAITS, None):
            try:
                return context.run_git(self.workspace, *args, env=env).strip()
            except context.ContextError as e:
                lock = re.search(r"'([^']+\.lock)': File exists", str(e))  # not, say, "Permission denied"
                if lock is None:
                    raise
                if wait is None:
                    raise context.ContextError(self._t("git_locked", file=Path(lock[1]))) from None
            time.sleep(wait)
        raise AssertionError("not reached")

    def _ensure_repo(self) -> None:
        self.workspace.mkdir(parents=True, exist_ok=True)
        if not (self.workspace / ".git").exists():
            self._git("init", "-q")
        # Git knows where the file is: a worktree or a submodule has no .git folder of its own.
        exclude = self.workspace / self._git("rev-parse", "--git-path", "info/exclude")
        exclude.parent.mkdir(parents=True, exist_ok=True)
        current = exclude.read_bytes().decode("utf-8", "replace").splitlines() if exclude.exists() else []
        missing = [pattern for pattern in LOCAL_EXCLUDES if pattern not in current]
        if missing:
            with exclude.open("a", encoding="utf-8") as f:
                f.write("\n# Rens Office: these never belong in a commit\n" + "\n".join(missing) + "\n")
        self._keep(self._write_launchers)

    def _write_launchers(self) -> None:
        """Puts the `shot` tool where an agent in this project can run it, whatever is on its PATH."""
        python = Path(sys.executable).as_posix()
        tool = (Path(__file__).parent / "shot.py").as_posix()
        folder = self.workspace / OFFICE_DIR
        folder.mkdir(parents=True, exist_ok=True)
        usage = "a look at a page. Usage: sh .rens-office/shot <file, folder or address> [steps]"
        (folder / "shot").write_text(f'#!/bin/sh\n# Rens Office: {usage}\nexec "{python}" "{tool}" "$@"\n', encoding="utf-8")
        # chcp: cmd.exe takes the file's text for the console's encoding, and the folders may be named in Russian.
        (folder / "shot.cmd").write_bytes(f'@rem Rens Office: {usage}\r\n@chcp 65001 >nul\r\n@"{python}" "{tool}" %*\r\n'.encode())

    def _commit(self, message: str, accepted: bool = False) -> str:
        """Commits the project's files as they are.

        Only `accepted` work goes by the user's own rules for commits: the pre-commit hook and a
        signature. The other commits are the office's bookkeeping, and a rule that fails there would
        keep a task from even starting. A hook for messages is skipped in both: the message is the
        office's own, so nobody could make it pass.
        """
        self._add_all()
        if accepted:
            self._run_hook()
        unsigned = [] if accepted else ["--no-gpg-sign"]
        self._git(*self._identity(), "commit", "-q", "--allow-empty", "--no-verify", *unsigned, "-m", message)
        return self._git("rev-parse", "HEAD")

    def _run_hook(self) -> None:
        """The project's own pre-commit hook looks at the work. One that only tidies the files up
        refuses them the first time and takes the result, so it is asked again."""
        for again in (True, False):
            before = self._git("write-tree")
            try:
                self._git("-c", f"alias.rens-hook={RUN_HOOK}", "rens-hook")
                return
            except context.ContextError as e:
                self._add_all()
                if not again or self._git("write-tree") == before:
                    raise HookRefused(self._t("hook_refused"), e.said) from None

    def _add_all(self, env: dict[str, str] | None = None) -> None:
        """Stages every file of the project, the new ones too, but leaves out a git repository inside
        it: git takes in no more than a link to one, and nothing at all while there is an empty one."""
        inner = [f":(exclude,literal){path}" for path in self._inner_repos(env)]
        self._git("add", "-A", *(["--", ".", *inner] if inner else []), env=env)

    def _inner_repos(self, env: dict[str, str] | None = None) -> list[str]:
        """The git repositories inside the project that are not its submodules."""
        # New files are listed one by one, so a folder in that list is one git does not look into.
        new = self._git("ls-files", "--others", "--exclude-standard", "-z", env=env).split("\0")
        return [path.rstrip("/") for path in new if path.endswith("/")]

    def _mention_inner_repos(self) -> None:
        """Says once that the office leaves a repository inside the project alone; a developer who has
        just cloned something there hears it too."""
        try:
            new = [path for path in self._inner_repos() if path not in self._inner_said]
        except context.ContextError:
            return
        if new:
            self._inner_said.update(new)
            note = self._t("log_inner_repo", names=", ".join(f"{path}/" for path in new))
            self._log_entry("office", "error", note)
            with self._lock:
                self._tell_desks("inner repo", note)

    def _tree_now(self) -> str:
        """The project's files as they are now, as a git tree: tracked and new ones, not the ignored.

        Built in an index of its own, so neither what the user has staged nor a git command that an
        agent is running right now is touched.
        """
        index = self.workspace / self._git("rev-parse", "--git-path", "index")
        with tempfile.TemporaryDirectory(prefix="rens-office-") as folder:
            own = Path(folder) / "index"
            if index.is_file():
                # With its time: git tells by it which files may have changed since it was written.
                shutil.copy2(index, own)
            env = {"GIT_INDEX_FILE": str(own)}
            self._add_all(env)
            return self._git("write-tree", env=env)

    def _keep_tree(self, tree: str, parent: str, message: str, ref: str) -> str:
        """Keeps a tree in git as a commit under `ref`, off the user's branches. Returns the commit."""
        commit = self._git(*self._identity(), "commit-tree", tree, "-p", parent, "-m", message)
        self._git("update-ref", ref, commit)
        return commit

    def _identity(self) -> list[str]:
        """Commits go out under the user's git name, so GitHub credits them; else under the office's."""
        try:
            name, email = self._git("config", "user.name"), self._git("config", "user.email")
        except context.ContextError:  # git exits with 1 for a setting that is not there
            return OFFICE_GIT_IDENTITY
        return [] if name and email else OFFICE_GIT_IDENTITY
