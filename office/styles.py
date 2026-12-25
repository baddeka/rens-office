"""frontren's style directions: references, a few distinct looks, and the chosen one as DESIGN.md."""

from __future__ import annotations

from reviewer.claude_code import ClaudeCodeRun, ClaudeCodeStopped

from .core import file_names, shorten
from .designer import (
    DESIGN_FILE,
    STYLE_PROMPT,
    STYLE_TOOLS,
    StylesOutput,
    design_md,
    figma_tools,
    parse_styles,
    style_request,
)
from .memory import write_file
from .team import NAMES


class Styles:
    """Asking frontren for style directions, and keeping the chosen one."""

    def propose_styles(self, brief: str, files=None) -> None:
        """frontren looks for references and proposes a few styles; it only reads, so backren may work meanwhile."""
        brief = brief.strip()
        attachments = self._attachments(files)
        with self._lock:
            self._desk_free("frontend")
            self.agents["frontend"]["status"] = "thinking"
            self._phrase("frontend", "styles_thinking")
            notes = self._files_note("style_files", attachments)
            if self.styles:
                names = "; ".join(d["name"] for d in self.styles["directions"])
                notes += "\n\n" + self._t("styles_before", names=names)
            desk = self.desks["frontend"]
            run = desk.run = ClaudeCodeRun(
                style_request(brief, self.task, self._t("reply_in"), notes),
                cwd=self.workspace,
                tools=STYLE_TOOLS,
                system_prompt=STYLE_PROMPT,
                json_schema=StylesOutput.model_json_schema(),
                model=self._model("frontend"),
                effort=self._effort("frontend"),
                persist_session=False,
                plugin_dirs=self._plugin_dirs["frontend"],
                mcp_tools=figma_tools(brief, self.task),
                patient=True,
            )
            if self._closed:
                run.stop()
        self._log_entry("user", "styles", self._t("log_styles", brief=brief or "—") + file_names(attachments))
        self._emit_state()
        self._start(self._find_styles, run, brief)

    def choose_style(self, index) -> None:
        """Writes the chosen direction to DESIGN.md, which frontren follows from then on."""
        with self._lock:
            if not self.styles:
                raise ValueError(self._t("no_styles"))
            try:
                n = int(index)
            except (TypeError, ValueError):
                raise ValueError(self._t("bad_style")) from None
            if not 0 <= n < len(self.styles["directions"]):
                raise ValueError(self._t("bad_style"))
            # A developer at work may be reading the file, and a review would see it change midway.
            self._busy_check()
            direction = self.styles["directions"][n]
            # A project file: the developers build from it, and checkren sees it in the change.
            try:
                write_file(self.workspace / DESIGN_FILE, design_md(direction))
            except OSError as e:  # say, the file is open in an editor that locks it (Windows)
                raise ValueError(self._t("design_not_saved", error=e.strerror or e)) from None
            self.styles["chosen"] = n
            if self.agents["frontend"]["status"] == "idle":
                self._phrase("frontend", "style_chosen", name=shorten(direction["name"], 40))
        self._log_entry("user", "style", self._t("log_style_chosen", name=direction["name"]))
        self._emit_state()

    def _find_styles(self, run: ClaudeCodeRun, brief: str) -> None:
        desk = self.desks["frontend"]
        try:
            result = run.run(lambda e: self._on_agent_event("frontend", e, keep_session=False))
            directions, best = parse_styles(result.structured_output)
        except Exception as e:
            # Like any run, it must end in "idle", or frontren could never get a task again.
            stopped = isinstance(e, ClaudeCodeStopped)
            self._log_entry("frontend", "error", self._t("log_stopped") if stopped else str(e))
            with self._lock:
                self.agents["frontend"]["skill"] = None
            self._announce("frontend", "stopped" if stopped else "went_wrong", "idle")
            if not stopped:
                self._notice("problem", "frontend", "notice_failed", name=NAMES["frontend"], error=e)
        else:
            with self._lock:
                self.styles = {"brief": brief, "directions": directions, "recommended": best, "chosen": None}
                self.cost_usd += result.cost_usd or 0
                self.agents["frontend"]["skill"] = None
            names = "; ".join(d["name"] for d in directions)
            self._log_entry("frontend", "styles", self._t("log_styles_ready", n=len(directions), names=names))
            self._announce("frontend", "styles_ready", "idle", n=len(directions))
            self._notice("done", "frontend", "notice_styles", n=len(directions))
        finally:
            with self._lock:
                if desk.run is run:
                    desk.run = None
                if self.question and self.question["agent"] == "frontend":
                    self._show_question()  # a style to choose may be just what it asked about
        self._emit_state()
        # The office may have waited for frontren: notes to send back, a task in the queue, or an idea.
        self._queue_step()
        self._autopilot_handoff()
