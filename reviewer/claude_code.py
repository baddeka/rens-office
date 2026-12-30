"""Runs Claude Code headless (`claude -p`), so a Claude subscription can be used instead of an API key."""

from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import subprocess
import threading
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import clean_json
from .processes import end_tree, kill_tree, over, start

CLAUDE_BIN = os.environ.get("CLAUDE_BIN", "claude")
# How long an abandoned run gets to exit after SIGTERM before it is killed outright.
STOP_GRACE_SECONDS = 10
# What makes a run patient: Claude Code waits for a used-up session limit to reset, and keeps asking
# while Claude is overloaded, instead of failing. A limit that takes longer than six hours to reset,
# like most of a week's, still ends the run at once.
PATIENCE = {
    "CLAUDE_CODE_RETRY_WATCHDOG": "1",
    "CLAUDE_CODE_RETRY_WATCHDOG_MAX_USAGE_LIMIT_WAIT_MS": str(6 * 60 * 60 * 1000),
}
# Claude Code ends a run only when the agent's background commands have ended, and a server never does:
# an agent that forgot about one would keep its desk, and the queue behind it, until Stop. Without
# them the agent starts a server from the shell, and start() sees to it that it ends with the run.
NO_BACKGROUND = {"CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1"}


def claude_command(name: str | None = None) -> list[str] | None:
    """How to start Claude Code, or None when it is not installed.

    npm gives Windows a claude.cmd, and cmd.exe, which runs such files, cuts a command at its first
    line end, somewhere in the agent's instructions. So the program inside that file is started itself.
    """
    found = shutil.which(name or CLAUDE_BIN)
    if found is None or not found.lower().endswith(".cmd"):
        return [found] if found else None
    folder = Path(found).parent
    inside = re.search(r'"%(?:dp0%|~dp0)\\?([^"%]+)"\s+%\*', Path(found).read_text(encoding="utf-8", errors="replace"))
    program = folder / inside[1].replace("\\", "/") if inside else None
    if program is None or not program.is_file():
        return [found]
    if program.suffix.lower() == ".exe":
        return [str(program)]
    node = folder / "node.exe"
    return [str(node) if node.is_file() else shutil.which("node") or "node", str(program)]


class ClaudeCodeError(Exception):
    pass


class ClaudeCodeStopped(ClaudeCodeError):
    """The run was ended by stop()."""

    def __init__(self):
        super().__init__("stopped")


@dataclass
class RunResult:
    session_id: str | None
    text: str
    structured_output: dict | None
    cost_usd: float | None
    model: str | None


class ClaudeCodeRun:
    """One `claude -p` process. Streams its events to `on_event` and returns the final result."""

    def __init__(
        self,
        prompt: str,
        *,
        cwd: Path,
        tools: list[str],
        system_prompt: str | None = None,
        append_system_prompt: str | None = None,
        json_schema: dict | None = None,
        model: str | None = None,
        effort: str | None = None,
        resume: str | None = None,
        accept_edits: bool = False,
        persist_session: bool = True,
        plugin_dirs: list[Path] | None = None,
        mcp_tools: list[str] | None = None,
        claude_bin: str | None = None,
        patient: bool = False,
    ):
        self.prompt = prompt
        self.cwd = cwd
        self.patient = patient
        self.claude_bin = claude_bin or CLAUDE_BIN
        self._proc: subprocess.Popen | None = None
        self._lock = threading.Lock()
        self._stopped = False

        args = ["-p", "--output-format", "stream-json", "--verbose"]
        # --tools limits which built-in tools exist at all; "" disables every one.
        args += ["--tools", ",".join(tools)]
        if tools or mcp_tools:
            args += ["--allowedTools", *tools, *(mcp_tools or [])]
        # Claude Code connects every MCP server the user set up, and their tools fill the context
        # even when they may not be used. A run gets the servers only when it is given MCP tools.
        if not mcp_tools:
            args.append("--strict-mcp-config")
        if system_prompt:
            args += ["--system-prompt", system_prompt]
        if append_system_prompt:
            args += ["--append-system-prompt", append_system_prompt]
        if json_schema:
            args += ["--json-schema", json.dumps(json_schema)]
        if model:
            args += ["--model", model]
        if effort:
            args += ["--effort", effort]
        if resume:
            args += ["--resume", resume]
        if accept_edits:
            args += ["--permission-mode", "acceptEdits"]
        if not persist_session:
            args.append("--no-session-persistence")
        # Plugins loaded this way exist for this run only, so each agent can get its own skills.
        for directory in plugin_dirs or []:
            args += ["--plugin-dir", str(directory)]
        self.args = args

    def run(self, on_event: Callable[[dict], None] | None = None) -> RunResult:
        command = claude_command(self.claude_bin)
        if command is None:
            raise ClaudeCodeError(
                f"`{self.claude_bin}` not found: install Claude Code and sign in with `claude`"
            )
        with self._lock:
            if self._stopped:
                raise ClaudeCodeStopped()
            # stderr joins stdout so neither pipe can fill up while the other is read.
            self._proc = start(
                [*command, *self.args],
                cwd=self.cwd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                # Claude Code speaks UTF-8 whatever the system's locale is (cp1251 on a Russian Windows).
                encoding="utf-8",
                errors="replace",
                # The user's own settings for patience come first.
                env={**(PATIENCE if self.patient else {}), **os.environ, **NO_BACKGROUND},
            )
        ender = threading.Thread(target=self._end_leftovers, daemon=True)
        ender.start()
        try:
            return self._follow(self._proc, on_event)
        finally:
            ender.join()

    def _end_leftovers(self) -> None:
        """Ends what the agent left running once Claude Code has ended. Not after the output is read
        to its end: something left running may hold it open, and the run would never be over."""
        self._proc.wait()
        over(self._proc)

    def _follow(self, proc: subprocess.Popen, on_event: Callable[[dict], None] | None) -> RunResult:
        assert proc.stdin and proc.stdout
        # The prompt goes through stdin so large diffs never hit argv limits. A thread writes it,
        # so a prompt bigger than the pipe buffer can't block while output waits to be read.
        writer = threading.Thread(target=_write_and_close, args=(proc.stdin, self.prompt), daemon=True)
        writer.start()

        result: dict | None = None
        other = deque(maxlen=5)  # the last lines that are not events, usually an error message
        try:
            for line in proc.stdout:
                line = line.strip()
                if not line:
                    continue
                try:
                    event = clean_json.loads(line)
                except json.JSONDecodeError:
                    other.append(line)
                    continue
                if not isinstance(event, dict):
                    continue
                if event.get("type") == "result":
                    result = event
                if on_event:
                    on_event(event)
        except BaseException:
            # Nobody will read the rest of this run, so it must not go on editing files on its own.
            # Closing the pipe first frees a process stuck writing to it instead of waiting out the grace.
            with contextlib.suppress(OSError):
                proc.stdout.close()
            end_tree(proc, STOP_GRACE_SECONDS)
            raise

        if self._stopped:
            # Claude Code ended; the commands it started that ignored the request end now too.
            kill_tree(proc, force=True)
        returncode = proc.wait()
        writer.join()

        if self._stopped:
            raise ClaudeCodeStopped()
        if result is None:
            detail = other[-1] if other else f"exit code {returncode}"
            raise ClaudeCodeError(f"Claude Code exited without a result: {detail}")
        if result.get("is_error"):
            said = str(result.get("result") or result.get("subtype"))
            # "/login" is a command of Claude Code's own window.
            raise ClaudeCodeError(f"Claude Code error: {said.replace('run /login', 'run `claude auth login` in a terminal')}")

        models = list((result.get("modelUsage") or {}).keys())
        return RunResult(
            session_id=result.get("session_id"),
            text=result.get("result") or "",
            structured_output=result.get("structured_output"),
            cost_usd=result.get("total_cost_usd"),
            model=models[0] if models else None,
        )

    def stop(self) -> None:
        with self._lock:
            self._stopped = True
            if self._proc is not None and self._proc.poll() is None:
                kill_tree(self._proc)

    def kill(self) -> None:
        """Like stop(), without asking: for a run that did not end after stop()."""
        with self._lock:
            self._stopped = True
            if self._proc is not None and self._proc.poll() is None:
                kill_tree(self._proc, force=True)


def _write_and_close(stream, text: str) -> None:
    try:
        stream.write(text)
        stream.close()
    except (BrokenPipeError, OSError):
        pass  # the process exited early; its output says why
