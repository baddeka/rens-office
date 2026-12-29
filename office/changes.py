"""What the agents changed since the task began: showing it, throwing it away, and bringing it back.

As a task begins, the office keeps the project's files as they are in git, off the user's branches.
The changes are counted from there, so edits the user made by hand before the task are never part of
them. Throwing the work away puts those files back and keeps the work in git the same way, so it can
be brought back until the next task starts.
"""

from __future__ import annotations

import os
import re
import shutil
import time
from pathlib import Path

from reviewer import context

from .designer import DESIGN_FILE, design_md
from .memory import OFFICE_DIR

START_REF = "refs/rens-office/start"
THROWN_REFS = "refs/rens-office/thrown"
# Files only the thrown-away .gitignore was hiding (a build, a local database): out of the way here,
# since without it they would count as part of the next task's change.
THROWN_DIR = OFFICE_DIR / "thrown"

# What the page is sent of a change: enough to read, not a whole lock file.
MAX_FILE_LINES = 400
MAX_LINES = 4000
MAX_LINE_CHARS = 400

STATUSES = {"A": "added", "D": "deleted", "R": "renamed"}
HUNK = re.compile(r"@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@ ?(.*)")


class Changes:
    """The change since the task began: read it, throw it away, bring it back."""

    def _mark_start(self) -> None:
        """Remembers the project's files as a task begins; called under the lock. Repositories inside
        the project are no part of them, so the message names the ones that are there."""
        try:
            message = "\n".join(["office: the files as the task began", "", *self._inner_repos()])
            self.start = self._keep_tree(self._tree_now(), "HEAD", message, START_REF)
        except context.ContextError:
            self.start = None  # the last accepted commit stands in for it, so the task still starts

    def _start_point(self) -> tuple[str, str]:
        """The commit that keeps the files as the task began, and the branch's commit back then."""
        if self.start:
            return self.start, self._git("rev-parse", f"{self.start}^")
        return self.baseline, self.baseline

    def changes(self) -> dict:
        """The files changed since the task began, with their lines. Fine to ask for while an agent works."""
        with self._lock:
            if self.task is None:
                raise ValueError(self._t("no_task_yet"))
            start, _ = self._start_point()
        return {"files": changed_files(self.workspace, start, self._tree_now())}

    def throw_away(self) -> None:
        """Puts the files back to how they were before the task, and keeps the work for bring_back()."""
        with self._lock:
            self._busy_check()
            if self.task is None:
                raise ValueError(self._t("nothing_to_throw"))
            start, head = self._start_point()
            title = self.task_title or "work"
            tree = self._tree_now()
            ref = f"{THROWN_REFS}/{time.strftime('%Y%m%d-%H%M%S')}-{tree[:7]}"
            work = self._keep_tree(tree, start, f"office: thrown away: {title}", ref)
            count = len(_names(self.workspace, start, work))
            try:
                aside = self._put_back(start, set_aside=True)
            except context.ContextError:
                self._put_back(work)  # a file someone holds open: all of the work stays, not half of it
                self._git("reset", "-q")
                raise
            if self._git("rev-parse", "HEAD^{tree}") != self._git("rev-parse", f"{head}^{{tree}}"):
                # Someone committed during the task. History is never rewritten: a commit undoes it.
                message = f"office: thrown away: {title}"
                undo = self._git(*self._identity(), "commit-tree", f"{head}^{{tree}}", "-p", "HEAD", "-m", message)
                self._git("update-ref", "HEAD", undo)
            self._git("reset", "-q")
            self.thrown = {
                "title": title,
                "task": self.task,
                "owner": self.owner,
                "verdict": self.verdict,
                "reply": self.desks[self.owner].reply,
                "question": self.question,
                "unfinished": self.unfinished,
                "start": self.start,
                "commit": work,
                "ref": ref,
                "tree": self._tree_now(),
                "aside": aside,
                "time": time.time(),
            }
            self.task = None
            self.task_title = None
            self.unfinished = None
            self.verdict = None
            self.queue_on = False  # the next task would be the end of bringing this one back
            self._drop_question()
            for idea in self.ideas or []:
                if self.start and idea.get("start") == self.start:
                    idea["handed"] = False  # it can go to a developer again
            self.start = None
            self._match_style()
            for desk in self.desks.values():
                desk.reply = None
            # A conversation remembers writing those files, so the next message says they are gone.
            self._tell_desks("thrown", self._t("thrown_note", title=title))
            self._phrase(self.owner, "thrown_waiting")
            self.agents["reviewer"]["status"] = "idle"
            self._phrase("reviewer", "reviewer_waiting")
        said = self._t("log_thrown", title=title, count=count)
        if aside:
            said += " " + self._t("log_set_aside", names=", ".join(aside), folder=THROWN_DIR.as_posix())
        self._log_entry("user", "thrown", said)
        self._emit_state()
        self._start(self._show_page)

    def bring_back(self) -> None:
        """Undoes the last throw_away(), unless a task has started or the files have changed since."""
        with self._lock:
            self._busy_check()
            thrown = self.thrown
            if not thrown or self.task is not None:
                raise ValueError(self._t("nothing_to_bring_back"))
            if self._tree_now() != thrown["tree"]:
                raise ValueError(self._t("changed_since_thrown", ref=thrown["ref"]))
            self._put_back(thrown["commit"])
            self._git("reset", "-q")
            for path in thrown["aside"]:
                _move(self.workspace / THROWN_DIR / path, self.workspace / path)
            self.task = thrown["task"]
            self.task_title = thrown["title"]
            self.owner = thrown["owner"]
            self.verdict = thrown["verdict"]
            self.unfinished = thrown.get("unfinished")
            self.start = thrown["start"]
            self.thrown = None
            for idea in self.ideas or []:
                if self.start and idea.get("start") == self.start:
                    idea["handed"] = True
            self._match_style()
            self._untell_desks("thrown")
            self.desks[self.owner].reply = thrown["reply"]
            self._phrase(self.owner, "brought_back")
            self.question = thrown.get("question")
            if self.question:
                self._show_question()
        self._log_entry("user", "thrown", self._t("log_brought_back", title=thrown["title"]))
        self._emit_state()
        self._start(self._show_page)

    def _put_back(self, commit: str, set_aside: bool = False) -> list[str]:
        """Makes the project's files those of `commit`: changed ones restored, new ones removed.

        Leaves git's index at that commit too. With `set_aside`, moves what is left over and would
        now count as new out of the project, and returns the paths moved.
        """
        self._add_all()  # so git knows the new files too, and removes them itself
        self._git("read-tree", "--reset", "-u", commit)
        if not set_aside:
            return []
        shutil.rmtree(self.workspace / THROWN_DIR, ignore_errors=True)  # from the time before
        left = context.run_git(
            self.workspace, "ls-files", "--others", "--exclude-standard", "--directory", "--no-empty-directory", "-z"
        )
        paths = [path.rstrip("/") for path in left.split("\0") if path]
        # A repository that was inside the project before the task is the user's, and stays where it is.
        theirs = self._git("log", "-1", "--format=%b", commit).splitlines() if self.start else self._inner_repos()
        return [
            path for path in paths
            if not any(repo == path or repo.startswith(f"{path}/") for repo in theirs)
            and _move(self.workspace / path, self.workspace / THROWN_DIR / path)
        ]

    def _match_style(self) -> None:
        """The style marked as chosen is the one DESIGN.md holds, now that the file may be another."""
        if not self.styles:
            return
        try:
            text = (self.workspace / DESIGN_FILE).read_text(encoding="utf-8")
        except (OSError, ValueError):
            self.styles["chosen"] = None
            return
        for n, direction in enumerate(self.styles["directions"]):
            if design_md(direction) == text:
                self.styles["chosen"] = n


def _move(source: Path, target: Path) -> bool:
    """Moves a file or folder, into the folder of that name if there is one. False when it can't
    be moved, say because a program holds it open; nothing is ever overwritten."""
    if source.is_dir() and not source.is_symlink() and target.is_dir():
        return all([_move(child, target / child.name) for child in list(source.iterdir())])
    if os.path.lexists(target):
        return False
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        source.rename(target)
    except OSError:
        return False
    return True


def _names(repo: Path, before: str, after: str) -> list[tuple[str, str, str | None]]:
    """(status letter, path, the path before a rename) of each file that differs between two trees."""
    fields = context.run_git(repo, "diff-tree", "-r", "-M", "--no-ext-diff", "--name-status", "-z", before, after)
    parts = iter(fields.split("\0"))
    names = []
    for status in parts:
        if not status:
            break
        first = next(parts)
        names.append((status[0], next(parts), first) if status[0] in "RC" else (status[0], first, None))
    return names


def changed_files(repo: Path, before: str, after: str) -> list[dict]:
    """The files that differ between two trees, for the page: {"path", "from", "status", "added",
    "removed", "binary", "lines", "more"}. A line is [sign, old number, new number, text]; a sign of
    "@" starts a part further down the file. `more` counts the lines left out."""
    names = _names(repo, before, after)
    patch = context.run_git(
        repo, "diff-tree", "-r", "-M", "-p", "--no-ext-diff", "--no-textconv", "--no-color", before, after
    )
    # Every line of a file's content is prefixed in a patch, so these words only ever start a file's part.
    parts = [part.split("\n") for part in ("\n" + patch).split("\ndiff --git ")[1:]]
    files, room, at = [], MAX_LINES, 0
    for status, path, before_path in names:
        # A file that became a link, or the other way round, is shown by git as deleted and added.
        size = 2 if status == "T" else 1
        lines, added, removed, binary = _patch_lines(parts[at : at + size])
        at += size
        shown = lines[: min(MAX_FILE_LINES, room)]
        room -= len(shown)
        files.append(
            {
                "path": path,
                "from": before_path,
                "status": STATUSES.get(status, "changed"),
                "added": added,
                "removed": removed,
                "binary": binary,
                "lines": shown,
                "more": len(lines) - len(shown),
            }
        )
    return files


def _patch_lines(parts: list[list[str]]) -> tuple[list[list], int, int, bool]:
    """The lines of one file's patch, how many were added and removed, and whether it is binary."""
    lines: list[list] = []
    added = removed = old = new = 0
    binary = False
    for part in parts:
        inside = False  # a part opens with git's own lines about the file, up to its first "@@"
        for line in part:
            if hunk := HUNK.match(line):
                old, new, inside = int(hunk[1]), int(hunk[2]), True
                lines.append(["@", old, new, hunk[3][:MAX_LINE_CHARS]])
                continue
            if not inside:
                binary = binary or line.startswith("Binary files ")
                continue
            sign, text = line[:1], line[1:].rstrip("\r")
            text = text if len(text) <= MAX_LINE_CHARS else text[:MAX_LINE_CHARS] + "…"
            if sign == "+":
                lines.append(["+", None, new, text])
                added, new = added + 1, new + 1
            elif sign == "-":
                lines.append(["-", old, None, text])
                removed, old = removed + 1, old + 1
            elif sign == " ":
                lines.append([" ", old, new, text])
                old, new = old + 1, new + 1
    return lines, added, removed, binary
