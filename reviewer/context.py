"""Collects what the reviewer looks at: the diff, changed files, and check results."""

from __future__ import annotations

import locale
import os
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from .processes import kill_tree, over, start

# Git's well-known empty tree: diffing against it shows every file as added.
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"

MAX_FILE_BYTES = 100_000
# Written by package managers and read by nobody, yet they can be most of a change.
LOCK_FILES = {
    "package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml", "bun.lock", "poetry.lock", "uv.lock",
    "Pipfile.lock", "pdm.lock", "Cargo.lock", "composer.lock", "Gemfile.lock", "go.sum", "pubspec.lock", "Podfile.lock",
}
MAX_CHECK_OUTPUT_CHARS = 20_000
# After a check has exited or been killed, how long to wait for the rest of its output.
KILLED_OUTPUT_SECONDS = 5
# How often a running check is looked at, so one that exited is not mistaken for one still running.
CHECK_POLL_SECONDS = 1


class ContextError(Exception):
    said = ""  # what git printed, when it is about a git command


@dataclass
class FileSnapshot:
    path: str
    content: str | None
    skipped_reason: str | None = None
    # A new file's every line is already in the diff, so its content need not be sent twice.
    is_new: bool = False


@dataclass
class CheckResult:
    command: str
    exit_code: int | None
    output: str
    timed_out: bool = False
    truncated: bool = False

    @property
    def passed(self) -> bool:
        return self.exit_code == 0 and not self.timed_out


@dataclass
class ReviewContext:
    description: str
    diff: str
    files: list[FileSnapshot] = field(default_factory=list)
    checks: list[CheckResult] = field(default_factory=list)


# Git for Windows stops at paths of 260 characters, which a page's built files can reach, unless told otherwise.
LONG_PATHS = ("-c", "core.longpaths=true") if os.name == "nt" else ()


def run_git(repo: Path, *args: str, env: dict[str, str] | None = None) -> str:
    """Runs git in `repo` and returns what it printed; `env` adds to the environment it runs in."""
    if not repo.is_dir():
        raise ContextError(f"not a folder: {repo}")
    try:
        # Git prints file contents as they are, in any encoding, so undecodable bytes are replaced.
        proc = subprocess.run(
            ["git", *LONG_PATHS, *args],
            cwd=repo,
            stdin=subprocess.DEVNULL,  # a hook that asks something would wait for an answer forever
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            env={**os.environ, "LANGUAGE": "en", **(env or {})},  # its messages in English: some are read here
        )
    except FileNotFoundError as e:
        raise ContextError("git is not installed") from e
    if proc.returncode != 0:
        error = ContextError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
        error.said = proc.stderr.strip()
        raise error
    return proc.stdout


def _paths(repo: Path, *args: str) -> list[str]:
    """Paths printed by git with -z, which keeps non-ASCII names as they are instead of quoting them."""
    return [p for p in run_git(repo, *args, "-z").split("\0") if p]


def _has_head(repo: Path) -> bool:
    try:
        run_git(repo, "rev-parse", "--verify", "--quiet", "HEAD")
    except ContextError:
        return False
    return True


def _resolve_target(repo: Path, base: str | None) -> tuple[str, str]:
    """Returns (git ref to diff the working tree against, human description)."""
    if base:
        merge_base = run_git(repo, "merge-base", base, "HEAD").strip()
        return merge_base, f"changes since {base} (merge-base {merge_base[:10]})"
    if _has_head(repo):
        return "HEAD", "uncommitted changes against HEAD"
    return EMPTY_TREE, "all files (repository has no commits yet)"


def read_snapshot(repo: Path, rel_path: str) -> FileSnapshot:
    path = repo / rel_path
    if path.is_dir():
        return FileSnapshot(rel_path, None, "a git repository of its own")
    if not path.is_file():
        return FileSnapshot(rel_path, None, "deleted")
    if path.name in LOCK_FILES:
        return FileSnapshot(rel_path, None, "written by a package manager")
    if path.stat().st_size > MAX_FILE_BYTES:
        return FileSnapshot(rel_path, None, f"larger than {MAX_FILE_BYTES} bytes")
    data = path.read_bytes()
    if b"\0" in data:
        return FileSnapshot(rel_path, None, "binary")
    try:
        return FileSnapshot(rel_path, data.decode("utf-8"))
    except UnicodeDecodeError:
        return FileSnapshot(rel_path, None, "not UTF-8")


def collect_diff(repo: Path, base: str | None = None) -> ReviewContext:
    target, description = _resolve_target(repo, base)
    locks = [f":(exclude,glob)**/{name}" for name in sorted(LOCK_FILES)]
    # The same plain diff whatever the user's git is set up to show.
    plain = ["--no-ext-diff", "--no-color", "--src-prefix=a/", "--dst-prefix=b/"]
    diff = run_git(repo, "diff", *plain, target, "--", ".", *locks)
    changed = set(_paths(repo, "diff", "--name-only", target))
    added = set(_paths(repo, "diff", "--name-only", "--diff-filter=A", target))
    untracked = _paths(repo, "ls-files", "--others", "--exclude-standard")

    # Untracked files never show up in `git diff`, but they are part of the change.
    for rel_path in untracked:
        if rel_path not in changed:
            changed.add(rel_path)
            added.add(rel_path)
            diff += _untracked_as_diff(repo, rel_path)

    files = [read_snapshot(repo, p) for p in sorted(changed)]
    for snapshot in files:
        snapshot.is_new = snapshot.path in added
    return ReviewContext(description=description, diff=diff, files=files)


def _untracked_as_diff(repo: Path, rel_path: str) -> str:
    snapshot = read_snapshot(repo, rel_path)
    if snapshot.content is None:
        return f"\nnew file {rel_path} ({snapshot.skipped_reason}, content not shown)\n"
    lines = snapshot.content.splitlines()
    body = "".join(f"+{line}\n" for line in lines)
    return (
        f"diff --git a/{rel_path} b/{rel_path}\n"
        f"new file (untracked)\n--- /dev/null\n+++ b/{rel_path}\n"
        f"@@ -0,0 +1,{len(lines)} @@\n{body}"
    )


def collect_files(repo: Path, paths: list[str]) -> ReviewContext:
    files = []
    root = repo.resolve()
    for p in paths:
        path = (repo / p).resolve()
        if not path.is_file():
            raise ContextError(f"not a file: {p}")
        if not path.is_relative_to(root):
            raise ContextError(f"outside the repository: {p}")
        files.append(read_snapshot(repo, path.relative_to(root).as_posix()))
    return ReviewContext(description=f"full review of {len(files)} file(s)", diff="", files=files)


def run_check(
    command: str,
    repo: Path,
    timeout: float = 600,
    on_start: Callable[[subprocess.Popen], None] | None = None,
) -> CheckResult:
    """Runs one check. `on_start` receives the process as soon as it exists, so it can be ended early."""
    # stderr goes into stdout so the output reads in the order it was printed.
    proc = start(command, shell=True, cwd=repo, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    deadline = time.monotonic() + timeout
    try:
        if on_start:
            on_start(proc)
        while True:
            try:
                output, _ = proc.communicate(timeout=min(CHECK_POLL_SECONDS, deadline - time.monotonic()))
                break
            except subprocess.TimeoutExpired:
                if proc.poll() is not None:
                    # The command is done, but something it started still holds the pipe open: what
                    # is left of its group ends, and what left the group is not waited for.
                    kill_tree(proc, force=True)
                    output = _rest_of_output(proc)
                    break
                if time.monotonic() >= deadline:
                    raise
    except subprocess.TimeoutExpired:
        kill_tree(proc, force=True)
        output, truncated = _tail(_text(_rest_of_output(proc)))
        return CheckResult(command, None, output, timed_out=True, truncated=truncated)
    except BaseException:
        # Ctrl+C: the command has its own session, so the terminal's signal never reached it.
        kill_tree(proc, force=True)
        proc.wait()
        raise
    finally:
        over(proc)

    output, truncated = _tail(_text(output))
    return CheckResult(command, proc.returncode, output, truncated=truncated)


def _rest_of_output(proc: subprocess.Popen) -> bytes:
    """The output of an ended check, without waiting on a process that left its session."""
    try:
        output, _ = proc.communicate(timeout=KILLED_OUTPUT_SECONDS)
        return output
    except subprocess.TimeoutExpired as e:
        # Something the command detached (setsid, a daemon) still holds the pipe open.
        proc.wait()
        # On Windows a reader thread holds the pipe, and closing it would wait for that thread.
        if proc.stdout and os.name != "nt":
            proc.stdout.close()
        return e.output or b""


def _text(output: bytes) -> str:
    """What a check printed. On Windows a program may print in the system's own encoding, cp1251 on a
    Russian one, and another UTF-8, so each line that is no UTF-8 is read as the system's."""
    output = output.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    try:
        return output.decode()
    except UnicodeDecodeError:
        return "\n".join(_line(line) for line in output.split(b"\n"))


def _line(line: bytes) -> str:
    try:
        return line.decode()
    except UnicodeDecodeError:
        return line.decode(locale.getencoding(), "replace")


def _tail(output: str) -> tuple[str, bool]:
    # Failures are usually reported at the end, so keep the tail.
    if len(output) <= MAX_CHECK_OUTPUT_CHARS:
        return output, False
    return output[-MAX_CHECK_OUTPUT_CHARS:], True
