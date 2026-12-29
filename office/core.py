"""The office's shared core: its state, its events, the agents' speech bubbles, and who may work when."""

from __future__ import annotations

import json
import queue
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

from reviewer.claude_code import STOP_GRACE_SECONDS, ClaudeCodeRun
from reviewer.llm import EFFORTS
from reviewer.processes import kill_tree

from .i18n import LANGUAGES, has, t
from .memory import LOG_FILE, LOG_LIMIT, append_line
from .settings import save_setting
from .team import (
    DEFAULT_ROUNDS,
    DEVELOPER_TOOLS,
    DEVELOPERS,
    MODEL_CHOICES,
    NAMES,
    PLUGINS,
    ROLES,
    SKILLS_DIR,
    TASTE_SKILL,
    describe_tool,
    load_skills,
    skill_name,
)


class Busy(Exception):
    pass


@dataclass
class Desk:
    """A developer's own state: the run in progress, its Claude Code conversation, its last reply,
    and what its next message has to tell it first, each thing under a name of its own."""

    run: ClaudeCodeRun | None = None
    session_id: str | None = None
    reply: str | None = None
    notes: dict[str, str] = field(default_factory=dict)


class OfficeCore:
    """The state every part of the office shares, its events and log, the agents' bubbles, the
    rules on who may work when, and stopping it all. `Office` (agents.py) adds the rest of the
    work to it: building, reviewing, ideas, styles, the autopilot and the look at the page."""

    def __init__(
        self,
        workspace: Path,
        *,
        model: str | None = None,
        effort: str | None = None,
        developer_tools: list[str] | None = None,
        lang: str = "en",
        skills: bool = True,
        design_plugin: Path | None = None,
        choices_file: Path | None = None,
        look: bool = True,
        preview_port: int | None = None,
    ):
        if lang not in LANGUAGES:
            raise ValueError(f"unknown language: {lang}")
        self.lang = lang
        self.workspace = workspace
        self.model = model
        self.effort = effort
        self.developer_tools = developer_tools if developer_tools is not None else DEVELOPER_TOOLS
        # Whether the office opens the project's page in a browser, to show it and to check it.
        self.look = look
        # The port the project's page is served on for the user to open, when the office serves it.
        self.preview_port = preview_port
        # frontren designs with Taste Skill when it is there (see taste.py), else with its own design skills.
        self.design_skill = TASTE_SKILL if design_plugin and skills else None
        plugins = {role: [SKILLS_DIR / plugin for plugin in PLUGINS[role]] for role in ROLES}
        plugins["frontend"].append(design_plugin if self.design_skill else SKILLS_DIR / "frontend-classic")
        self._plugin_dirs = {role: dirs if skills else [] for role, dirs in plugins.items()}
        self.skills = {role: [skill for plugin in dirs for skill in load_skills(plugin)] for role, dirs in self._plugin_dirs.items()}
        # Each agent's model and effort as picked on the page, kept in `choices_file` between starts.
        # None is "auto": the command line's --model / --effort, else what Claude Code picks.
        self._choices_file = choices_file
        self.choices = {role: {"model": None, "effort": None} for role in ROLES}
        self._load_choices()

        self._lock = threading.RLock()
        self._subscribers: list[queue.Queue] = []
        self._snapshots = 0
        self._log: deque[dict] = deque(maxlen=LOG_LIMIT)
        # Each developer's desk: its run, its conversation and its last reply, which a re-review
        # hears as its side of each note.
        self.desks = {dev: Desk() for dev in DEVELOPERS}
        self._ideator_run: ClaudeCodeRun | None = None
        # The idea maker keeps one conversation, so asking again on a topic brings new ideas.
        self._ideator_session: str | None = None
        # The reviewer's run and the check being run, so Stop and shutdown() can end them.
        self._review_run: ClaudeCodeRun | None = None
        self._review_stopped = False
        self._check_proc = None
        self._limits_run: ClaudeCodeRun | None = None
        self._look_proc = None
        self._look_lock = threading.Lock()  # one look at a time: they share the screenshots' folder
        # Set by shutdown(): any run that starts afterwards is stopped at once.
        self._closed = False
        self._threads: list[threading.Thread] = []

        waiting = {**{dev: "dev_waiting" for dev in DEVELOPERS}, "reviewer": "reviewer_waiting", "ideator": "ideator_waiting"}
        self.agents = {role: {"status": "idle", "bubble": self._t(waiting[role]), "skill": None} for role in ROLES}
        # The phrase behind each bubble, so a language switch can say it again; None for live text.
        self._bubble_src: dict[str, tuple[str, dict] | None] = {role: (waiting[role], {}) for role in ROLES}
        # Who has the current task: its review notes go back to the same developer.
        self.owner = "backend"
        self.baseline: str | None = None
        # The project's files as the task began, and the work last thrown away (see changes.py).
        self.start: str | None = None
        self.thrown: dict | None = None
        self.task: str | None = None
        self.task_title: str | None = None
        # What the developer at work was asked, until it is done: what is still here when nobody works
        # was cut short, by Stop, a failure, or the office closing.
        self.unfinished: str | None = None
        # The tasks waiting their turn, and whether the next one starts by itself (see task_queue.py):
        # {"id", "text", "title", "developer", "files", "idea"}.
        self.queue: list[dict] = []
        self.queue_on = False
        # What a developer asked the user: {"id", "agent", "text", "options"} (see questions.py).
        self.question: dict | None = None
        self.verdict: dict | None = None
        self.topic: str | None = None
        self.ideas: list[dict] | None = None
        # The office's last look at the project's page: {"state", "page", "shots", "problems", "faint", "time"}.
        self.preview: dict | None = None
        # frontren's style directions: {"brief", "directions", "recommended", "chosen"}; the chosen
        # one is the project's DESIGN.md.
        self.styles: dict | None = None
        self.cost_usd = 0.0
        # The tasks accepted in this project, oldest first: {"title", "commit", "time", "by", "work"},
        # and "undone", the commit that took it out again (see history.py).
        self.history: list[dict] = []
        # The subscription's usage limits, from the last rate_limit_event any agent's run reported.
        self.limits: list[dict] | None = None
        # halted: why the current autopilot run ended ("approved", "limit", "error", "stopped").
        self.autopilot = {"enabled": False, "max_rounds": DEFAULT_ROUNDS, "round": 0, "halted": None}
        # The user's answer about the project's checks: {"digest", "allowed"} for one exact list of
        # commands; the checks waiting for that answer, {"commands", "digest"}; and the checks as a
        # developer's run started, to tell the ones it wrote (see checks.py).
        self.checks_decision: dict | None = None
        self.pending_checks: dict | None = None
        self._checks_before: str | None = None

        self._inner_said: set[str] = set()  # the repositories inside the project the user has heard about
        self._ensure_repo()
        self._saved: str | None = None
        self._load_state()
        self._look_at_checks()

    def snapshot(self) -> dict:
        with self._lock:
            self._snapshots += 1
            return {
                # The page gets snapshots as events and as answers to its clicks, and one can overtake
                # another on the way; by this number it keeps to the newest.
                "order": self._snapshots,
                "agents": {k: dict(v) for k, v in self.agents.items()},
                "task": self.task,
                "owner": self.owner,
                "unfinished": self.unfinished is not None,
                "thrown": {"title": self.thrown["title"], "time": self.thrown["time"]} if self.thrown else None,
                # A copy: the event is sent later, and by then send_rework may have changed the verdict.
                "verdict": dict(self.verdict) if self.verdict else None,
                "project": {"name": self.workspace.name, "path": str(self.workspace)},
                "history": [dict(done) for done in self.history],
                "queue": [dict(item) for item in self.queue],
                "queue_on": self.queue_on,
                "question": dict(self.question) if self.question else None,
                "cost_usd": round(self.cost_usd, 4),
                "limits": [dict(window) for window in self.limits] if self.limits else None,
                "limits_checking": self._limits_run is not None,
                "choices": {role: dict(choice) for role, choice in self.choices.items()},
                "defaults": {"model": self.model, "effort": self.effort},
                "model_choices": list(MODEL_CHOICES),
                "effort_choices": list(EFFORTS),
                "topic": self.topic,
                "ideas": [dict(idea) for idea in self.ideas] if self.ideas else None,
                "styles": dict(self.styles) if self.styles else None,
                "preview": {**self.preview, "port": self.preview_port} if self.preview else None,
                "lang": self.lang,
                "autopilot": dict(self.autopilot),
                "pending_checks": dict(self.pending_checks) if self.pending_checks else None,
                "skills": {
                    role: [
                        {"name": s["name"], "label": self._skill_label(s)} for s in skills
                    ]
                    for role, skills in self.skills.items()
                },
            }

    def _skill_label(self, skill: dict) -> str:
        key = f"skill_{skill['name']}"
        return self._t(key) if has(self.lang, key) else skill["description"]

    def _t(self, key: str, **values) -> str:
        return t(self.lang, key, **values)

    def set_language(self, lang: str) -> None:
        if lang not in LANGUAGES:
            raise ValueError(self._t("unknown_language"))
        with self._lock:
            self.lang = lang
            # Phrases switch language; text the agents wrote themselves stays as written.
            for name, source in self._bubble_src.items():
                if source:
                    key, values = source
                    self.agents[name]["bubble"] = self._t(key, **values)
        self._emit_state()

    def _load_choices(self) -> None:
        if self._choices_file is None or not self._choices_file.is_file():
            return
        try:
            saved = json.loads(self._choices_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return  # an unreadable file only means auto everywhere; the next choice rewrites it
        agents = saved.get("agents") if isinstance(saved, dict) else None
        if isinstance(agents, dict) and "backend" not in agents:
            agents["backend"] = agents.get("worker")  # saved before there were two developers
        for role in ROLES:
            choice = agents.get(role) if isinstance(agents, dict) else None
            if isinstance(choice, dict):
                self.choices[role] = {
                    "model": choice.get("model") if choice.get("model") in MODEL_CHOICES else None,
                    "effort": choice.get("effort") if choice.get("effort") in EFFORTS else None,
                }

    def set_choice(self, agent: str, model: str | None, effort: str | None) -> None:
        """Picks the model and effort of an agent's next runs; None for auto."""
        if agent not in ROLES or model not in (None, *MODEL_CHOICES) or effort not in (None, *EFFORTS):
            raise ValueError(self._t("bad_choice"))
        with self._lock:
            choices = {role: dict(choice) for role, choice in self.choices.items()}
            choices[agent] = {"model": model, "effort": effort}
            if self._choices_file is not None:
                # Saved first, so a choice that could not be kept is not shown as taken.
                save_setting(self._choices_file, "agents", choices)
            self.choices = choices
        self._emit_state()

    def _model(self, agent: str) -> str | None:
        return self.choices[agent]["model"] or self.model

    def _effort(self, agent: str) -> str | None:
        return self.choices[agent]["effort"] or self.effort

    def subscribe(self) -> tuple[queue.Queue, list[dict]]:
        q: queue.Queue = queue.Queue()
        with self._lock:
            self._subscribers.append(q)
            return q, list(self._log)

    def unsubscribe(self, q: queue.Queue) -> None:
        with self._lock:
            if q in self._subscribers:
                self._subscribers.remove(q)

    def _broadcast(self, event: dict) -> None:
        for q in list(self._subscribers):
            q.put(event)

    def _emit_state(self) -> None:
        self._save_state()
        self._broadcast({"type": "state", "state": self.snapshot()})

    def _log_entry(self, agent: str, kind: str, text: str) -> None:
        entry = {"agent": agent, "kind": kind, "text": text, "time": time.time()}
        with self._lock:
            self._log.append(entry)
            self._keep(lambda: append_line(self.workspace / LOG_FILE, json.dumps(entry, ensure_ascii=False)))
        self._broadcast({"type": "log", "entry": entry})

    def _notice(self, kind: str, agent: str, key: str, **values) -> None:
        """Tells the page that the office now waits for the user, so it can ring: what went on ended
        as "done" or as a "problem", or `agent` has a "question"."""
        self._broadcast({"type": "notice", "kind": kind, "agent": agent, "text": self._t(key, **values)})

    def _set_agent(self, agent: str, status: str | None = None, bubble: str | None = None) -> None:
        with self._lock:
            if status is not None:
                self.agents[agent]["status"] = status
            if bubble is not None:
                self.agents[agent]["bubble"] = bubble
                self._bubble_src[agent] = None
        self._emit_state()

    def _phrase(self, agent: str, key: str, **values) -> None:
        """Puts a translatable phrase in an agent's bubble, without telling the page yet."""
        with self._lock:
            self.agents[agent]["bubble"] = self._t(key, **values)
            self._bubble_src[agent] = (key, values)

    def _announce(self, agent: str, key: str, status: str | None = None, **values) -> None:
        self._phrase(agent, key, **values)
        self._set_agent(agent, status)

    def _busy_check(self) -> None:
        if not self.workspace.is_dir():
            raise Busy(self._t("folder_gone", folder=self.workspace))
        # The developers share one folder, so one of them works at a time, and never during a review.
        for dev in DEVELOPERS:
            if self.agents[dev]["status"] == "working":
                raise Busy(self._t("busy_dev", name=NAMES[dev]))
        if self.agents["reviewer"]["status"] == "reviewing":
            raise Busy(self._t("busy_reviewer"))

    def _desk_free(self, developer: str) -> None:
        """A developer at work, or looking for a style, takes nothing else on."""
        if self.agents[developer]["status"] in ("working", "thinking"):
            raise Busy(self._t("busy_dev", name=NAMES[developer]))

    def _tell_desks(self, name: str, note: str) -> None:
        """Has each developer whose conversation remembers this project hear `note` with its next message."""
        for desk in self.desks.values():
            if desk.session_id:
                desk.notes[name] = note

    def _untell_desks(self, name: str) -> bool:
        """Takes back a note that no longer holds. False when a developer has heard it already."""
        waiting = [desk.notes.pop(name, None) for desk in self.desks.values() if desk.session_id]
        return all(waiting)

    def _building(self) -> bool:
        """Whether a developer or the reviewer is at work, which the autopilot waits for."""
        try:
            self._busy_check()
        except Busy:
            return True
        return False

    def _start(self, target, *args) -> None:
        thread = threading.Thread(target=target, args=args, daemon=True)
        with self._lock:
            # Finished threads are dropped, so the list stays as short as the work in progress.
            self._threads = [t for t in self._threads if t.is_alive()] + [thread]
        thread.start()

    def stop(self, agent: str) -> None:
        if agent == "reviewer":
            self._stop_review()
            return
        if agent not in (*DEVELOPERS, "ideator"):
            raise ValueError(self._t("bad_agent"))
        with self._lock:
            run = self._ideator_run if agent == "ideator" else self.desks[agent].run
        if run is None:
            raise ValueError(self._t("not_running", name=NAMES[agent]))
        run.stop()

    def shutdown(self, grace: float = STOP_GRACE_SECONDS) -> None:
        """Stops every agent and check, so nothing runs or edits files after the office is gone.

        Runs that start later (the autopilot, a request already under way) are stopped as they start.
        """
        with self._lock:
            self._closed = True
            runs = [
                r
                for r in (*(desk.run for desk in self.desks.values()), self._ideator_run, self._review_run, self._limits_run)
                if r is not None
            ]
            check = self._check_proc
            browser = self._look_proc
        for run in runs:
            run.stop()
        for proc in (check, browser):
            if proc is not None:
                kill_tree(proc, force=True)
        # The office exits next, so the runs get a moment to end and are then ended outright.
        self.wait_idle(grace)
        for run in runs:
            run.kill()

    def close(self, reload: bool = True) -> None:
        """Lets the project go: its work stops, its state is saved, and the pages showing it reload."""
        self.shutdown()
        self._save_state()
        if reload:
            self._broadcast({"type": "reload"})

    def _on_agent_event(self, agent: str, event: dict, keep_session: bool = True) -> None:
        if event.get("type") == "system" and event.get("subtype") == "init":
            # A developer's run continues its conversation; a style search is a one-off.
            if agent in DEVELOPERS and keep_session:
                with self._lock:
                    desk = self.desks[agent]
                    desk.session_id = event.get("session_id") or desk.session_id
            return
        if event.get("type") == "system" and event.get("subtype") == "api_retry":
            self._on_retry(agent, event)
            return
        if event.get("type") == "rate_limit_event":
            self._update_limits(event.get("rate_limit_info"))
            return
        if event.get("type") != "assistant":
            return
        for block in event.get("message", {}).get("content", []):
            if block.get("type") == "tool_use":
                args = block.get("input") or {}
                text = describe_tool(block.get("name", ""), args, self.lang)
                if block.get("name") == "Skill":
                    with self._lock:
                        self.agents[agent]["skill"] = skill_name(args)
                self._log_entry(agent, "skill" if block.get("name") == "Skill" else "tool", text)
                self._set_agent(agent, bubble=text)
            elif block.get("type") == "text" and block.get("text", "").strip():
                text = block["text"].strip()
                self._log_entry(agent, "say", text)
                self._set_agent(agent, bubble=shorten(text))

    def wait_idle(self, timeout: float = 10) -> None:
        """Waits until no agent thread is running, including ones the autopilot starts."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            with self._lock:
                alive = [thread for thread in self._threads if thread.is_alive()]
            if not alive:
                return
            alive[0].join(max(0.0, deadline - time.monotonic()))


def file_names(files: list[Path]) -> str:
    """The attached files, as a line under the task or topic in the log."""
    return "\n📎 " + ", ".join(path.name for path in files) if files else ""


def shorten(text: str, limit: int = 90) -> str:
    first = next(iter(text.strip().splitlines()), "")
    return first if len(first) <= limit else first[: limit - 1] + "…"
