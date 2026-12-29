"""The accepted tasks: what each one changed, taking one back out, and putting it in again.

When a task is accepted, the office also keeps it in git as a single commit of its own, off the
user's branches, whose parent holds the files as the task began. That commit is the task and nothing
else: not the edits made by hand before it, and all of it even if there were commits along the way.
Undoing a task reverts it on top of everything accepted since, so the other tasks stay as they are.
"""

from __future__ import annotations

import contextlib
import tempfile
from pathlib import Path

from reviewer import context

from .changes import changed_files
from .merging import settle

ACCEPTED_REFS = "refs/rens-office/accepted"
UNDONE_REFS = "refs/rens-office/undone"


class History:
    """Looking back at an accepted task, undoing it, and bringing it back."""

    def _keep_accepted(self, start: str, title: str) -> str | None:
        """Keeps the task just committed as one commit on top of the files it began from."""
        try:
            return self._keep_tree("HEAD^{tree}", start, f"office: {title}", f"{ACCEPTED_REFS}/{self.baseline[:12]}")
        except context.ContextError:
            return None  # the accepted commit stands in for it

    def _accepted(self, commit) -> dict:
        for done in self.history:
            if done["commit"] == commit:
                return done
        raise ValueError(self._t("no_such_task"))

    def _work_of(self, done: dict) -> str:
        """The commit that holds the task's own change; for a task accepted before the office kept
        one, the accepted commit, which also has the edits made by hand before it."""
        work = self._commit_or_none(done.get("work")) or self._commit_or_none(done["commit"])
        if work is None:
            raise ValueError(self._t("work_gone", title=done["title"]))
        return work

    def accepted_changes(self, commit) -> dict:
        """The files an accepted task changed, with their lines."""
        with self._lock:
            work = self._work_of(self._accepted(commit))
        return {"files": changed_files(self.workspace, f"{work}^", work)}

    def undo(self, commit) -> None:
        """Takes one accepted task's change out of the project, and leaves the other tasks alone."""
        with self._lock:
            done = self._accepted(commit)
            title = done["title"]
            if done.get("undone"):
                raise ValueError(self._t("already_undone", title=title))
            work, message = self._work_of(done), f"office: undone: {title}"
            if not self._git("diff", "--name-only", f"{work}^", work):
                raise ValueError(self._t("nothing_to_undo", title=title))
            undone, beside = self._reverse(work, "undo", title, message)
            # Where the project had none of it left, this is the commit that bringing it back turns around.
            done["undone"] = undone or self._keep_tree(f"{work}^^{{tree}}", work, message, f"{UNDONE_REFS}/{work[:12]}")
            self._tell_desks(f"undone {commit}", self._t("undone_note", title=title))
            self._phrase(done.get("by", "backend"), "undone_waiting")
        self._log_entry("user", "undone", self._t("log_undone", title=title) + self._beside_note(beside))
        self._emit_state()
        self._start(self._show_page)

    def redo(self, commit) -> None:
        """Puts an undone task's change back into the project."""
        with self._lock:
            done = self._accepted(commit)
            title = done["title"]
            if not done.get("undone"):
                raise ValueError(self._t("not_undone", title=title))
            undone = self._commit_or_none(done["undone"])
            if undone is None:
                raise ValueError(self._t("work_gone", title=title))
            _, beside = self._reverse(undone, "redo", title, f"office: back again: {title}")
            del done["undone"]
            if not self._untell_desks(f"undone {commit}"):
                self._tell_desks(f"back {commit}", self._t("redone_note", title=title))
            self._phrase(done.get("by", "backend"), "brought_back")
        self._log_entry("user", "undone", self._t("log_redone", title=title) + self._beside_note(beside))
        self._emit_state()
        self._start(self._show_page)

    def _beside_note(self, files: list[str]) -> str:
        """Lines can fit together and the code still not work, so the user hears where to look."""
        return " " + self._t("log_beside", files=", ".join(files)) if files else ""

    def _reverse(self, change: str, action: str, title: str, message: str) -> tuple[str | None, list[str]]:
        """Commits the project's files with the change of the commit `change` taken out again. Returns
        that commit, and the files where later work stands right next to the change. `action` says
        whose words an error uses: "undo" or "redo".

        There is no such commit when the files are without the change already: later work took it out,
        or the office was cut short right after doing it, before it could write that down.

        Git works it out in a copy of the project, so when later work touched the same lines, or
        anything else goes wrong, not one of the user's files has changed.
        """
        self._busy_check()
        if self.task is not None:
            raise ValueError(self._t("finish_first"))
        if self._tree_now() != self._git("rev-parse", "HEAD^{tree}"):
            self._commit(f"office: before {action}")  # the user's own edits, so none is lost or mixed in
        beside: list[str] = []
        with tempfile.TemporaryDirectory(prefix="rens-office-", ignore_cleanup_errors=True) as folder:
            copy, no_hooks = Path(folder) / "copy", Path(folder) / "hooks"
            no_hooks.mkdir()  # the project's own hooks must not run for a copy that is gone in a moment
            self._git("-c", f"core.hooksPath={no_hooks}", "worktree", "add", "--detach", str(copy), "HEAD")
            try:
                try:
                    context.run_git(copy, *self._identity(), "revert", "--no-commit", change)
                except context.ContextError:
                    beside = settle(copy)
                    if beside is None:
                        raise ValueError(self._t(f"{action}_conflict", title=title)) from None
                    if not beside:
                        raise  # it was not about two changes that met
                tree = context.run_git(copy, "write-tree").strip()
            finally:
                with contextlib.suppress(context.ContextError):  # git forgets a copy that is gone by itself
                    self._git("worktree", "remove", "--force", str(copy))
        if tree == self._git("rev-parse", "HEAD^{tree}"):
            return None, []
        commit = self._git(*self._identity(), "commit-tree", tree, "-p", "HEAD", "-m", message)
        try:
            self._put_back(commit)
        except context.ContextError:
            self._put_back("HEAD")  # a file someone holds open: all of it stays, not half of it
            raise
        self._git("update-ref", "HEAD", commit)
        self.baseline = commit  # what comes next is reviewed against the files as they are now
        return commit, beside
