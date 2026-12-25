"""The subscription's usage limits, as Claude Code reports them after each run."""

from __future__ import annotations

import time

from reviewer.claude_code import ClaudeCodeRun, ClaudeCodeStopped

from .team import NAMES

# Subscription limit windows as Claude Code names them, in the order the page shows them.
LIMIT_WINDOWS = ("five_hour", "seven_day", "seven_day_opus", "seven_day_sonnet")
# The cheapest request after which Claude Code reports the limits: no tools, a one-line prompt and
# the smallest model, about 1,500 tokens.
LIMITS_CHECK_PROMPT = "Reply with one dot."
LIMITS_CHECK_MODEL = "haiku"


class Limits:
    """Reading the limits with one tiny request, keeping the latest ones any run reported, and
    saying so when an agent waits for one to reset."""

    def refresh_limits(self) -> None:
        """Reads the subscription's limits with one tiny request, unless a check is under way."""
        with self._lock:
            if self._limits_run is not None or self._closed:
                return
            run = self._limits_run = ClaudeCodeRun(
                ".",
                cwd=self.workspace,
                tools=[],
                system_prompt=LIMITS_CHECK_PROMPT,
                model=LIMITS_CHECK_MODEL,
                persist_session=False,
            )
        self._emit_state()
        self._start(self._check_limits, run)

    def _check_limits(self, run: ClaudeCodeRun) -> None:
        try:
            run.run(self._on_limits_check_event)
        except ClaudeCodeStopped:
            pass
        except Exception as e:
            # The limits are a convenience: a failed check only leaves them unknown.
            self._log_entry("office", "error", self._t("limits_failed", error=str(e)))
        finally:
            with self._lock:
                self._limits_run = None
            self._emit_state()

    def _on_limits_check_event(self, event: dict) -> None:
        if event.get("type") == "rate_limit_event":
            self._update_limits(event.get("rate_limit_info"))

    def _update_limits(self, info) -> None:
        windows = limit_windows(info)
        if windows:
            with self._lock:
                self.limits = windows
            self._emit_state()

    def _on_retry(self, agent: str, event: dict) -> None:
        """Claude didn't answer, and Claude Code will ask again: in a moment, or when a usage limit resets."""
        limit = event.get("usage_limit")
        clock = clock_time(limit.get("resets_at")) if isinstance(limit, dict) else None
        if clock is not None:
            if self._bubble_src[agent] != ("waits_for_limit", {"time": clock}):  # one wait can be reported many times
                self._log_entry("office", "auto", self._t("log_limit_wait", name=NAMES[agent], time=clock))
                self._announce(agent, "waits_for_limit", time=clock)
        elif event.get("attempt") not in (1, 2):  # those two pass in a second or so
            self._announce(agent, "no_answer_yet")


def clock_time(moment) -> str | None:
    """A Unix time on this computer's clock, like 15:45; None when it isn't one."""
    if not isinstance(moment, (int, float)):
        return None
    try:
        return time.strftime("%H:%M", time.localtime(moment))
    except (ValueError, OverflowError, OSError):
        return None


def limit_windows(info) -> list[dict]:
    """The usage limit windows in a Claude Code rate_limit_event: how much is used and when it resets.

    `used` is a share of the window (0.28 is 28%), `resets_at` a Unix time. Anything unexpected
    gives no windows: the gauge must never stop an agent's run.
    """
    windows = info.get("unifiedWindows") if isinstance(info, dict) else None
    if not isinstance(windows, dict):
        return []
    result = [
        {"name": name, "used": window["utilization"], "resets_at": window.get("resetsAt"), "status": window.get("status")}
        for name, window in windows.items()
        if isinstance(window, dict) and isinstance(window.get("utilization"), (int, float))
    ]
    order = {name: n for n, name in enumerate(LIMIT_WINDOWS)}
    return sorted(result, key=lambda window: order.get(window["name"], len(order)))
