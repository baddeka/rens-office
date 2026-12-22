"""The autopilot: work, review and fixes in a loop, up to a number of rounds, until checkren approves."""

from __future__ import annotations

from .core import Busy
from .team import MAX_ROUNDS


class Autopilot:
    """Taking the loop's next step whenever a run ends, while the autopilot is on."""

    def set_autopilot(self, enabled: bool, max_rounds: int | None = None) -> None:
        with self._lock:
            if max_rounds is not None:
                try:
                    rounds = int(max_rounds)
                except (TypeError, ValueError):
                    raise ValueError(self._t("bad_rounds")) from None
                if not 1 <= rounds <= MAX_ROUNDS:
                    raise ValueError(self._t("bad_rounds"))
                self.autopilot["max_rounds"] = rounds
            turned_on = enabled and not self.autopilot["enabled"]
            turned_off = not enabled and self.autopilot["enabled"]
            self.autopilot["enabled"] = bool(enabled)
            if turned_on:
                self.autopilot["round"] = 0
                self.autopilot["halted"] = None
        if turned_on:
            self._log_entry("office", "auto", self._t("autopilot_on", max=self.autopilot["max_rounds"]))
        elif turned_off:
            self._log_entry("office", "auto", self._t("autopilot_off"))
        self._emit_state()
        if turned_on:
            # Pick up from wherever the work is now: a task in progress, or ideas waiting for one.
            self._autopilot_step()
            self._autopilot_handoff()

    def _autopilot_step(self) -> None:
        """Takes the next step of the work -> review -> fixes loop, if the autopilot is on."""
        with self._lock:
            pilot = self.autopilot
            # A closed office starts nothing: a run that ends as it closes must not set off the next one.
            if not pilot["enabled"] or pilot["halted"] or self.task is None or self._building() or self._closed:
                return
            verdict = self.verdict
            if verdict is None or verdict.get("sent"):
                action = "review"
            elif verdict["approved"]:
                pilot["halted"] = "approved"
                action = "done"
            elif pilot["round"] >= pilot["max_rounds"]:
                pilot["halted"] = "limit"
                action = "limit"
            elif self.agents[self.owner]["status"] == "thinking":
                return  # the notes wait for frontren's style search, which steps the loop on when it ends
            else:
                pilot["round"] += 1
                action = "rework"
            rounds, limit = pilot["round"], pilot["max_rounds"]

        try:
            if action == "review":
                self.request_review(auto=True)
            elif action == "rework":
                self._log_entry("office", "auto", self._t("autopilot_round", round=rounds, max=limit))
                self.send_rework()
            elif action == "done":
                self._log_entry("office", "auto", self._t("autopilot_done", rounds=rounds))
                self._emit_state()
            else:
                self._log_entry("office", "auto", self._t("autopilot_limit", max=limit))
                self._emit_state()
        except (Busy, ValueError):
            # Someone else started something in between; the next finished run steps again.
            pass

    def _autopilot_handoff(self) -> None:
        """With the autopilot on, fresh ideas go to the developer when the office is free."""
        with self._lock:
            if (
                not self.autopilot["enabled"] or not self.ideas or self.task is not None
                or self._building() or self._closed
            ):
                return
            # An idea with a `start` was built and thrown away: only the user gives it out again.
            best = next(
                (n for n, i in enumerate(self.ideas) if i["recommended"] and not i["handed"] and "start" not in i), None
            )
            if best is None or self.agents[self.ideas[best]["developer"]]["status"] == "thinking":
                return  # a developer looking for a style takes the idea when its search ends
        self._log_entry("office", "auto", self._t("autopilot_idea"))
        try:
            self.hand_off(best)
        except (Busy, ValueError):
            pass

    def _halt_autopilot(self, reason: str) -> None:
        with self._lock:
            if not self.autopilot["enabled"] or self.autopilot["halted"]:
                return
            self.autopilot["halted"] = reason
        self._log_entry("office", "auto", self._t(f"autopilot_{reason}"))
        self._emit_state()
