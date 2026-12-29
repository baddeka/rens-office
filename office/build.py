"""The developers at work: a task, the fixes after a review, and accepting the result."""

from __future__ import annotations

import time

from reviewer.claude_code import ClaudeCodeRun, ClaudeCodeStopped

from .core import file_names, shorten
from .designer import figma_tools
from .i18n import t
from .questions import split_question
from .repo import HookRefused
from .team import (
    CLASSIC_DEFER,
    CLASSIC_DESIGN,
    CLASSIC_MOTION,
    DEVELOPER_PROMPTS,
    DEVELOPERS,
    EXTRA_TOOLS,
    NAMES,
    TASTE_DEFER,
    TASTE_DESIGN,
)


def rework_prompt(verdict: dict, lang: str = "en") -> str:
    lines = [t(lang, "rework_approved" if verdict["approved"] else "rework_rejected")]
    if verdict["reasons"]:
        lines.append(t(lang, "rework_reasons", reasons="; ".join(verdict["reasons"])))
    lines.append("")
    for n, issue in enumerate(verdict["issues"], 1):
        where = f"{issue['file']}:{issue['line']}" if issue["line"] else issue["file"]
        location = f" {where}" if where else ""
        lines.append(f"{n}. [{issue['severity'].upper()}]{location}: {issue['title']}")
        lines.append(f"   {issue['explanation']}")
        lines.append(t(lang, "rework_fix", suggestion=issue["suggestion"]))
    lines.append("")
    lines.append(t(lang, "rework_footer"))
    return "\n".join(lines)


class Building:
    """Giving a developer a task or the review notes, running it, and accepting the work."""

    def start_task(
        self, text: str, developer: str = "backend", title: str | None = None, from_idea: bool = False, files=None
    ) -> None:
        text = text.strip()
        if not text:
            raise ValueError(self._t("empty_task"))
        if developer not in DEVELOPERS:
            raise ValueError(self._t("bad_developer"))
        attachments = self._attachments(files)
        with self._lock:
            self._busy_check()
            self._desk_free(developer)
            if self.baseline is None:
                # Everything after this commit is the developers' change, which is what gets reviewed.
                self.baseline = self._commit("office: before task")
            if self.task is None:  # a task on top of unaccepted work is part of the same change
                self._mark_start()
                self.thrown = None
            self._drop_question()  # the new task says what to do instead
            self.task = text
            self.task_title = shorten(title or text, 60)
            self.verdict = None
            self.autopilot["round"] = 0
            self.autopilot["halted"] = None
            self.owner = developer
            self.agents[developer]["status"] = "working"
            self._phrase(developer, "reading_task")
            self._phrase("reviewer", "reviewer_waiting")
            run = self._prepare(developer, text + self._files_note("task_files", attachments))
        if from_idea:
            self._log_entry(
                "ideator", "handoff", self._t("log_idea_handoff", name=NAMES[developer], title=self.task_title)
            )
        else:
            self._log_entry("user", "task", self._t("log_task", name=NAMES[developer], text=text) + file_names(attachments))
        self._emit_state()
        self._start(self._work, developer, run)

    def send_rework(self) -> None:
        with self._lock:
            self._busy_check()
            if not self.verdict or (self.verdict["approved"] and not self.verdict["issues"]):
                raise ValueError(self._t("nothing_to_fix"))
            if self.verdict.get("sent"):
                raise ValueError(self._t("already_sent"))
            self._desk_free(self.owner)
            prompt = rework_prompt(self.verdict, self.lang)
            # The verdict stays visible as the list being fixed, but it describes the old version now.
            self.verdict["sent"] = True
            developer = self.owner
            self.agents[developer]["status"] = "working"
            self._phrase(developer, "reading_findings")
            self.agents["reviewer"]["status"] = "idle"
            self._phrase("reviewer", "waiting_for_fixes")
            run = self._prepare(developer, prompt, with_task=True)
        self._log_entry("reviewer", "handoff", self._t("log_handoff", name=NAMES[developer]))
        self._emit_state()
        self._start(self._work, developer, run)

    def go_on(self, auto: bool = False) -> None:
        """Sets the developer back to work that was cut short, from the files as they are now;
        `auto` when the autopilot does it."""
        with self._lock:
            self._busy_check()
            asked, developer = self.unfinished, self.owner
            if asked is None:
                raise ValueError(self._t("nothing_to_go_on"))
            self._desk_free(developer)
            if self.autopilot["halted"] in ("stopped", "error"):
                self.autopilot["halted"] = None  # it stopped because the developer did
            self.agents[developer]["status"] = "working"
            self._phrase(developer, "reading_answer")
            run = self._prepare(developer, self._t("go_on", asked=asked), with_task=self.task not in asked)
            self.unfinished = asked  # not wrapped once more each time it is cut short
        if auto:
            self._log_entry("office", "auto", self._t("autopilot_go_on", name=NAMES[developer]))
        else:
            self._log_entry("user", "task", self._t("log_go_on", name=NAMES[developer]))
        self._emit_state()
        self._start(self._work, developer, run)

    def accept(self, auto: bool = False) -> None:
        """Commits the work, and starts the next task in the queue; `auto` when the autopilot does it."""
        with self._lock:
            self._busy_check()
            if self.task is None:
                raise ValueError(self._t("nothing_to_accept"))
            title = self.task_title or "work"
            start, _ = self._start_point()
            try:
                self.baseline = self._commit(f"office: accepted: {title}", accepted=True)
            except HookRefused as refused:
                self._note_refusal(refused.said)
                raise
            work = self._keep_accepted(start, title)
            self.history.append(
                {"title": title, "commit": self.baseline, "time": time.time(), "by": self.owner, "work": work}
            )
            # Accepted work is done; the next task, or the next idea, starts from this commit.
            self.task = None
            self.task_title = None
            self.unfinished = None
            self.start = None
            self.verdict = None
            self.queue_on = True
            self._drop_question()
            for desk in self.desks.values():
                desk.reply = None  # their reports are about work that is now done
            self._phrase(self.owner, "accepted_waiting")
            self.agents["reviewer"]["status"] = "idle"
            self._phrase("reviewer", "reviewer_waiting")
        if auto:
            self._log_entry("office", "auto", self._t("autopilot_next", title=title))
        else:
            self._log_entry("user", "accept", self._t("log_accept", commit=self.history[-1]["commit"][:8]))
        self._emit_state()
        self._queue_step()

    def _developer_prompt(self, developer: str) -> str:
        """The developer's system prompt; with Taste Skill, frontren's design skills are that one."""
        prompt = DEVELOPER_PROMPTS[developer]
        if developer == "frontend" and self.design_skill:
            prompt = prompt.replace(CLASSIC_DESIGN, TASTE_DESIGN).replace(CLASSIC_DEFER, TASTE_DEFER)
            prompt = prompt.replace(CLASSIC_MOTION, "")  # Taste Skill has its own motion layer
        return prompt

    def _prepare(self, developer: str, prompt: str, with_task: bool = False) -> ClaudeCodeRun:
        """Sets up a developer's next run; called under the lock, with its status set to working.

        The run exists before its thread starts, so Stop works from the first moment. A fresh
        conversation in a project with a past starts from the office's notes on it, and
        `with_task` adds the current task, which a rework's notes alone don't say. A developer
        who picks up the other one's unaccepted work hears that developer's report on it, once.
        """
        desk = self.desks[developer]
        desk.reply = None
        self.unfinished = prompt
        other = next(dev for dev in DEVELOPERS if dev != developer)
        if report := self.desks[other].reply:
            prompt = self._t("teammate_report", name=NAMES[other], report=report) + "\n\n" + prompt
            self.desks[other].reply = None
        if desk.session_id is None:
            prompt = self._project_context(with_task) + prompt
        elif desk.notes:
            prompt = "\n\n".join([*desk.notes.values(), prompt])
        desk.notes.clear()
        self._note_checks_before_run()
        desk.run = ClaudeCodeRun(
            # The language goes in every message: a resumed session keeps its original system prompt.
            # So does whether to ask: with the autopilot on, nobody is there to answer.
            f"{prompt}\n\n{self._t('dont_ask' if self.autopilot['enabled'] else 'may_ask')}\n\n{self._t('reply_in')}",
            cwd=self.workspace,
            tools=self.developer_tools + EXTRA_TOOLS[developer],
            append_system_prompt=self._developer_prompt(developer),
            model=self._model(developer),
            effort=self._effort(developer),
            resume=desk.session_id,
            accept_edits=True,
            plugin_dirs=self._plugin_dirs[developer],
            # A rework's notes don't repeat the link, but the task it fixes does.
            mcp_tools=figma_tools(prompt, self.task) if developer == "frontend" else None,
            patient=True,
        )
        if self._closed:
            desk.run.stop()
        return desk.run

    def _work(self, developer: str, run: ClaudeCodeRun) -> None:
        desk = self.desks[developer]
        try:
            result = run.run(lambda e: self._on_agent_event(developer, e))
        except Exception as e:
            self._trust_checks_the_developer_wrote()
            # Any failure must end in "idle": a stuck "working" would block the office for good.
            stopped = isinstance(e, ClaudeCodeStopped)
            self._log_entry(developer, "error", self._t("log_stopped") if stopped else str(e))
            with self._lock:
                self.agents[developer]["skill"] = None
            self._announce(developer, "stopped" if stopped else "went_wrong", "idle")
            self._halt_autopilot("stopped" if stopped else "error")
            if not stopped:
                self._notice("problem", developer, "notice_failed", name=NAMES[developer], error=e)
            return
        finally:
            with self._lock:
                if desk.run is run:  # a new task may already have its own run
                    desk.run = None

        self._trust_checks_the_developer_wrote()
        self._mention_inner_repos()
        report, question = split_question(result.text or "")
        with self._lock:
            title = self.task_title
            self.unfinished = None
            desk.session_id = result.session_id or desk.session_id
            desk.reply = report or None
            self.cost_usd += result.cost_usd or 0
            self.agents[developer]["skill"] = None
        if report:
            self._log_entry(developer, "result", report)
        if question:
            self._ask(developer, question)  # the work goes on when the user has answered
        else:
            self._announce(developer, "done", "idle")
            if not self.autopilot["enabled"]:
                self._notice("done", developer, "notice_ready", title=title)
        self._autopilot_step()
        with self._lock:
            reviewing = self.agents["reviewer"]["status"] == "reviewing"
        if not reviewing:
            self._show_page()  # a review that has started looks at the page itself
