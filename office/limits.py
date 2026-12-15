"""The subscription's usage limits, as Claude Code reports them after each run."""

from __future__ import annotations

from reviewer.claude_code import ClaudeCodeRun, ClaudeCodeStopped

# Subscription limit windows as Claude Code names them, in the order the page shows them.
LIMIT_WINDOWS = ("five_hour", "seven_day", "seven_day_opus", "seven_day_sonnet")
# The cheapest request after which Claude Code reports the limits: no tools, a one-line prompt and
# the smallest model, about 1,500 tokens.
LIMITS_CHECK_PROMPT = "Reply with one dot."
LIMITS_CHECK_MODEL = "haiku"


class Limits:
    """Reading the limits with one tiny request, and keeping the latest ones any run reported."""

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
