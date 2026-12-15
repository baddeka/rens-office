"""The project's own checks: shell commands from its .ai-review.toml, run before every review.

The office's developers can already run any command, so checks they write need no one's OK. Checks
the office did not see them write do: those a repository brought with it when the office first
opened it, and those changed while the office was not watching, say by a `git pull`. They wait on
the page, listed, until the user allows or refuses them; a review meanwhile goes on without them.
"""

from __future__ import annotations

import hashlib
import json

from reviewer.cli import ConfigError, load_config


def checks_digest(checks: list[str]) -> str:
    """Names one exact list of check commands, so a decision applies to that list only."""
    return hashlib.sha256(json.dumps(checks).encode()).hexdigest()


class Checks:
    """Deciding which of the project's checks may run."""

    def _project_checks(self) -> list[str]:
        try:
            return list(load_config(self.workspace).get("checks", []))
        except (ConfigError, OSError):
            return []  # a broken file is the review's to report

    def _look_at_checks(self) -> None:
        """Puts checks that wait for the user's OK on the page. Without Bash none run, so none wait."""
        checks = self._project_checks()
        digest = checks_digest(checks)
        decided = self.checks_decision
        if not checks or "Bash" not in self.developer_tools or (decided and decided["digest"] == digest):
            self.pending_checks = None
        else:
            self.pending_checks = {"commands": checks, "digest": digest}

    def _checks_allowed(self, checks: list[str]) -> bool:
        """Whether these checks may run now. Checks the user has not decided on go to the page."""
        digest = checks_digest(checks)
        with self._lock:
            decided = self.checks_decision
            if decided and decided["digest"] == digest:
                return decided["allowed"]
            self.pending_checks = {"commands": list(checks), "digest": digest}
        self._emit_state()
        return False

    def decide_checks(self, allow: bool, digest) -> None:
        """The user's answer about the checks the page listed; `digest` names the list they saw."""
        with self._lock:
            pending = self.pending_checks
            if not pending:
                raise ValueError(self._t("no_checks_to_decide"))
            stale = digest != pending["digest"] or checks_digest(self._project_checks()) != pending["digest"]
            if not stale:
                self.checks_decision = {"digest": pending["digest"], "allowed": bool(allow)}
                self.pending_checks = None
            else:
                self._look_at_checks()  # the page shows the checks as they are now
        if stale:
            self._emit_state()
            raise ValueError(self._t("checks_changed"))
        key = "log_checks_allowed" if allow else "log_checks_refused"
        self._log_entry("user", "checks", self._t(key, commands="; ".join(pending["commands"])))
        self._emit_state()

    def _note_checks_before_run(self) -> None:
        """Remembers the checks as a developer's run starts; called under the lock."""
        self._checks_before = checks_digest(self._project_checks())

    def _trust_checks_the_developer_wrote(self) -> None:
        """Checks that changed during a developer's run are its own: it could run them anyway."""
        checks = self._project_checks()
        digest = checks_digest(checks)
        with self._lock:
            before, self._checks_before = self._checks_before, None
            if before is None or digest == before:
                return
            self.checks_decision = {"digest": digest, "allowed": True}
            self.pending_checks = None
