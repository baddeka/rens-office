"""checkren's review: the project's checks, the look at the page, and the reviewer's verdict."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

from reviewer import context
from reviewer.claude_code import ClaudeCodeRun, ClaudeCodeStopped
from reviewer.cli import load_config
from reviewer.llm import BLOCKING, DEFAULT_EFFORT, Issue, Verdict, review
from reviewer.processes import kill_tree

from .i18n import t
from .team import NAMES

REVIEWER_PERSONA = (
    "In this office you are checkren, the reviewer. The developers whose work you check are backren "
    "(backend) and frontren (frontend); the ideas come from idearen."
)

REVIEWER_SKILLS_HINT = (
    "Before writing the verdict, load the review skills that match the change with the Skill tool: "
    "always edge-cases; test-review when tests were added or should have been; security-audit when "
    "the code handles input, files, commands, network or secrets; frontend-review for user interface "
    "code; design-review when the office gives you screenshots of the page; verify-fixes when notes "
    "from a previous review are listed."
)

# Files whose change can change what the page looks like, so it is looked at again.
PAGE_SUFFIXES = {
    ".html", ".htm", ".css", ".scss", ".sass", ".less", ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx",
    ".vue", ".svelte", ".astro", ".svg", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".json",
}

REVIEWER_LOOK_HINT = (
    "The office opened the project's page in a browser. Screenshots of it as it is now: {shots}. Open "
    "each with the Read tool and review how the page looks, with your design-review skill."
)

REVIEW_LANGUAGE = "Write the summary and every issue's title, explanation and suggestion in {language}."

FAST_FAIL_OUTPUT_CHARS = 2500


def fast_fail_verdict(failed: list[context.CheckResult], lang: str) -> Verdict:
    """A verdict built from failing checks alone, without asking the reviewer model."""
    issues = [
        Issue(
            severity="major",
            file="",
            line=0,
            title=t(lang, "check_failed_title", command=check.command),
            explanation=check.output.strip()[-FAST_FAIL_OUTPUT_CHARS:] or check.command,
            # The office's own look at the page is not a command the developer can run by its name.
            suggestion=t(lang, "fix_page" if check.command == t(lang, "page_check") else "make_check_pass"),
        )
        for check in failed
    ]
    return Verdict(
        approved=False,
        summary=t(lang, "fast_fail_summary", count=len(failed)),
        issues=issues,
        model="checks",
        reasons=[f"check failed: {check.command}" for check in failed],
    )


class Reviewing:
    """Running the checks and the reviewer on the change since the task began."""

    def request_review(self, auto: bool = False) -> None:
        with self._lock:
            self._busy_check()
            if self.baseline is None:
                raise ValueError(self._t("no_task_yet"))
            if self.question:
                raise ValueError(self._t("answer_first", name=NAMES[self.question["agent"]]))
            # On a re-review the reviewer checks that its earlier notes were fixed.
            previous = self.verdict["issues"] if self.verdict and self.verdict.get("sent") else None
            # Also when the verdict had no notes, only failing checks: the reply says what was done about them.
            reply = self.desks[self.owner].reply if previous is not None else None
            self._review_stopped = False
            self.agents["reviewer"]["status"] = "reviewing"
            self._phrase("reviewer", "looking_at_changes")
        if auto:
            self._log_entry("office", "auto", self._t("autopilot_review"))
        else:
            self._log_entry("user", "request", self._t("log_review_request"))
        self._emit_state()
        self._start(self._review, previous, reply)

    def _stop_review(self) -> None:
        """Ends the review: the check in progress or checkren's own run at once, and a look at the
        page, which takes seconds, when it is over."""
        with self._lock:
            if self.agents["reviewer"]["status"] != "reviewing":
                raise ValueError(self._t("not_running", name=NAMES["reviewer"]))
            self._review_stopped = True
            run, check = self._review_run, self._check_proc
        if run is not None:
            run.stop()
        if check is not None:
            kill_tree(check, force=True)

    def _review_goes_on(self) -> None:
        if self._review_stopped:
            raise ClaudeCodeStopped()

    def _track_review(self, run: ClaudeCodeRun) -> None:
        run.patient = True  # like the other agents' runs
        with self._lock:
            self._review_run = run
            if self._closed or self._review_stopped:
                run.stop()

    def _track_check(self, proc) -> None:
        with self._lock:
            self._check_proc = proc
            stopped = self._closed or self._review_stopped
        if stopped:
            kill_tree(proc, force=True)

    def _review(self, previous: list[dict] | None = None, reply: str | None = None) -> None:
        try:
            ctx = context.collect_diff(self.workspace, base=self.baseline)
            config = load_config(self.workspace)
            checks = config.get("checks", [])
            if checks and "Bash" not in self.developer_tools:
                # The developers can still edit .ai-review.toml, so without Bash its commands must not run either.
                self._log_entry("reviewer", "check", self._t("checks_skipped"))
                checks = []
            elif checks and not self._checks_allowed(checks):
                # Commands the office's agents did not write run only once the user allows them (checks.py).
                waiting = self.pending_checks is not None
                self._log_entry("reviewer", "check", self._t("checks_waiting" if waiting else "checks_refused"))
                checks = []
            for command in checks:
                self._announce("reviewer", "running", command=command[:60])
                try:
                    check = context.run_check(command, self.workspace, on_start=self._track_check)
                finally:
                    with self._lock:
                        self._check_proc = None
                self._review_goes_on()
                ctx.checks.append(check)
                self._log_entry("reviewer", "check", f"{'✓' if check.passed else '✗'} {command}")
            seen = None
            if config.get("page_check", True) and touches_page(ctx.diff):
                self._announce("reviewer", "looking_at_page")
                seen = self._look_at_page()
                self._review_goes_on()
            if seen is not None:
                broken = seen.problems()
                page = context.CheckResult(self._t("page_check"), 1 if broken else 0, "\n".join(broken))
                ctx.checks.append(page)
                self._log_entry("reviewer", "check", f"{'✓' if page.passed else '✗'} {page.command}")

            failed = [c for c in ctx.checks if not c.passed]
            if failed and config.get("fast_fail", True):
                # Broken checks mean the code will change anyway, so a full model review would be wasted.
                verdict = fast_fail_verdict(failed, self.lang)
                phrase = ("fast_fail_bubble", {})
            else:
                self._announce("reviewer", "reading_changes")
                language = REVIEW_LANGUAGE.format(language=self._t("language_name"))
                hint = REVIEWER_SKILLS_HINT if self._plugin_dirs["reviewer"] else None
                shots = [shot.relative_to(self.workspace).as_posix() for view in seen.views for shot in view.shots] if seen else []
                pictures = REVIEWER_LOOK_HINT.format(shots=", ".join(shots)) if shots and hint else None
                instructions = "\n\n".join(
                    filter(None, [config.get("instructions"), REVIEWER_PERSONA, hint, pictures, language])
                )
                try:
                    verdict = review(
                        ctx,
                        backend="claude-code",
                        model=self._model("reviewer"),
                        effort=self._effort("reviewer") or config.get("effort") or DEFAULT_EFFORT,
                        instructions=instructions,
                        cwd=self.workspace,
                        on_event=lambda e: self._on_agent_event("reviewer", e),
                        plugin_dirs=self._plugin_dirs["reviewer"],
                        previous=previous,
                        developer_reply=reply,
                        on_run=self._track_review,
                    )
                finally:
                    with self._lock:
                        self._review_run = None
                blocking = sum(1 for i in verdict.issues if i.severity in BLOCKING)
                if verdict.approved:
                    phrase = ("approved", {})
                else:
                    phrase = ("needs_fixes", {"count": blocking}) if blocking else ("checks_failed", {})
        except Exception as e:
            # A stuck "reviewing" would block the office, so every failure ends the review.
            stopped = self._review_stopped or self._closed
            self._log_entry("reviewer", "error", self._t("log_stopped") if stopped else str(e))
            with self._lock:
                self.agents["reviewer"]["skill"] = None
            self._announce("reviewer", "stopped" if stopped else "review_failed", "idle")
            self._halt_autopilot("stopped" if stopped else "error")
            if not stopped:
                self._notice("problem", "reviewer", "notice_failed", name=NAMES["reviewer"], error=e)
            return

        data = verdict_to_dict(verdict, ctx)
        with self._lock:
            title = self.task_title  # read here: with the verdict out, the work can be accepted at any moment
            self.verdict = data
            self.unfinished = None  # what is left to do is in the verdict now
            self.cost_usd += verdict.cost_usd or 0
            self.agents["reviewer"]["skill"] = None
        self._log_entry("reviewer", "verdict", verdict.summary)
        self._announce("reviewer", phrase[0], "approved" if verdict.approved else "rejected", **phrase[1])
        if not self.autopilot["enabled"]:
            if verdict.approved:
                self._notice("done", "reviewer", "notice_approved", title=title)
            else:
                self._notice("problem", "reviewer", "notice_rejected", title=title)
        self._autopilot_step()

    def _note_refusal(self, said: str) -> None:
        """Turns what the project's pre-commit hook has against the work into notes, as with a failed check."""
        check = context.CheckResult("pre-commit", 1, said)
        with self._lock:
            self.verdict = verdict_to_dict(
                fast_fail_verdict([check], self.lang), context.ReviewContext(description="", diff="", checks=[check])
            )
        self._log_entry("reviewer", "check", f"✗ {check.command}")
        self._announce("reviewer", "checks_failed", "rejected")


def touches_page(diff: str) -> bool:
    """Whether a change includes files that can change what the page looks like."""
    paths = (line[6:] for line in diff.splitlines() if line.startswith("+++ b/"))
    return any(Path(path).suffix.lower() in PAGE_SUFFIXES for path in paths)


def verdict_to_dict(verdict: Verdict, ctx: context.ReviewContext) -> dict:
    data = asdict(verdict)
    data["issues"] = [i.model_dump() for i in verdict.issues]
    data["checks"] = [{"command": c.command, "passed": c.passed} for c in ctx.checks]
    return data
