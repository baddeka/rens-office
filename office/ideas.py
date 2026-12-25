"""idearen at work: ideas on a topic, and handing one to a developer as the next task."""

from __future__ import annotations

from reviewer.claude_code import ClaudeCodeRun, ClaudeCodeStopped

from .core import Busy, file_names, shorten
from .ideator import IDEATOR_PROMPT, IDEATOR_TOOLS, IdeasOutput, idea_request, parse_ideas, task_from_idea
from .team import DEVELOPERS, NAMES


class Ideas:
    """Asking idearen for ideas, and handing one over."""

    def generate_ideas(self, topic: str, files=None) -> None:
        topic = topic.strip()
        if not topic:
            raise ValueError(self._t("empty_topic"))
        attachments = self._attachments(files)
        with self._lock:
            # The idea maker only reads, so it may think while the others work.
            if self.agents["ideator"]["status"] == "thinking":
                raise Busy(self._t("busy_ideator"))
            self.agents["ideator"]["status"] = "thinking"
            self._phrase("ideator", "ideator_thinking", topic=shorten(topic, 40))
            notes = self._files_note("topic_files", attachments)
            if self._ideator_session is None and self.ideas:
                # A fresh conversation does not know the ideas this project already has.
                notes += "\n\n" + self._t("ideas_before", titles="; ".join(idea["title"] for idea in self.ideas))
            run = self._ideator_run = ClaudeCodeRun(
                # Like the developers', every message of the resumed conversation names the language.
                idea_request(topic, self._t("reply_in"), notes),
                cwd=self.workspace,
                tools=IDEATOR_TOOLS,
                system_prompt=IDEATOR_PROMPT,
                json_schema=IdeasOutput.model_json_schema(),
                model=self._model("ideator"),
                effort=self._effort("ideator"),
                resume=self._ideator_session,
                plugin_dirs=self._plugin_dirs["ideator"],
                patient=True,
            )
            if self._closed:
                run.stop()
        self._log_entry("user", "topic", self._t("log_topic", topic=topic) + file_names(attachments))
        self._emit_state()
        self._start(self._ideate, run, topic)

    def hand_off(self, index, developer: str | None = None, later: bool = False) -> None:
        """Gives one of the ideas to a developer: the one idearen picked, unless named. It starts at
        once, or with `later` waits in the queue for its turn."""
        with self._lock:
            if not self.ideas:
                raise ValueError(self._t("no_ideas"))
            try:
                n = int(index)
            except (TypeError, ValueError):
                raise ValueError(self._t("bad_idea")) from None
            if not 0 <= n < len(self.ideas):
                raise ValueError(self._t("bad_idea"))
            idea = self.ideas[n]
            developer = developer or idea["developer"]
            text = task_from_idea(idea, self.topic or "", self._t("idea_intro"), self._t("idea_guard"))
            if later:
                if developer not in DEVELOPERS:
                    raise ValueError(self._t("bad_developer"))
                if idea["handed"]:
                    raise ValueError(self._t("already_handed"))
                self._enqueue({"text": text, "title": idea["title"], "developer": developer, "idea": idea["title"]})
            else:
                self._busy_check()
                self.start_task(text, developer, title=idea["title"], from_idea=True)
                idea["start"] = self.start  # so throwing the work away frees the idea again
            idea["handed"] = True
            idea["developer"] = developer
            self._phrase("ideator", "handed_off", name=NAMES[developer], title=shorten(idea["title"], 40))
        self._emit_state()
        if later:
            self._queue_step()

    def _ideate(self, run: ClaudeCodeRun, topic: str) -> None:
        try:
            result = run.run(lambda e: self._on_agent_event("ideator", e))
            ideas = parse_ideas(result.structured_output)
        except Exception as e:
            # As with the developer, a failure must never leave "thinking" behind.
            stopped = isinstance(e, ClaudeCodeStopped)
            self._log_entry("ideator", "error", self._t("log_stopped") if stopped else str(e))
            with self._lock:
                self.agents["ideator"]["skill"] = None
            self._announce("ideator", "stopped" if stopped else "ideas_failed", "idle")
            if not stopped:
                self._notice("problem", "ideator", "notice_failed", name=NAMES["ideator"], error=e)
            return
        finally:
            with self._lock:
                if self._ideator_run is run:
                    self._ideator_run = None

        with self._lock:
            self._ideator_session = result.session_id or self._ideator_session
            self.cost_usd += result.cost_usd or 0
            # The topic changes together with its ideas, so a stopped or failed run leaves both as they were.
            self.topic = topic
            self.ideas = ideas
            self.agents["ideator"]["skill"] = None
        titles = "; ".join(idea["title"] for idea in ideas)
        self._log_entry("ideator", "ideas", self._t("log_ideas", count=len(ideas), topic=topic, titles=titles))
        self._announce("ideator", "ideas_ready", "ready", count=len(ideas))
        self._autopilot_handoff()
        if not any(idea["handed"] for idea in ideas):  # the autopilot may have given one away already
            self._notice("done", "ideator", "notice_ideas", count=len(ideas), topic=topic)
