"""The office's look at the project's page: screenshots and problems for the preview and the review."""

from __future__ import annotations

import sys
import time
from pathlib import Path

from reviewer.processes import kill_tree

from . import eyes
from .memory import PREVIEW_DIR
from .preview import find_page


class Looking:
    """Opening the project's page in a browser and keeping what was seen."""

    def refresh_preview(self) -> None:
        """Looks at the project's page again, when the user asks."""
        self._start(self._show_page)

    def _show_page(self) -> None:
        """A look for the user's sake: failures only end up in the preview, never stop the work."""
        try:
            self._look_at_page()
        except Exception as e:
            print(f"Rens Office: could not look at the page: {e!r}", file=sys.stderr)

    def _look_at_page(self) -> eyes.Look | None:
        """Opens the project's page in a browser and keeps what was seen as the preview.

        Returns None when there is nothing to judge: no page that opens as it is, no browser, or a
        look that failed. A page that is there but broken is returned, problems and all.
        """
        if not self.look or self._closed:
            return None
        found = find_page(self.workspace)
        if found is None:
            self._set_preview(None)
            return None
        folder, page = found
        with self._look_lock:
            before = self.preview
            self._set_preview({**(before or {}), "state": "looking", "page": page})
            try:
                seen = eyes.look(str(folder / page), self.workspace / PREVIEW_DIR, on_browser=self._track_browser)
            except eyes.LookError as e:
                missing = str(e) == eyes.NO_BROWSER
                self._set_preview({"state": "no_browser" if missing else "failed", "page": page, "error": str(e)})
                return None
            finally:
                with self._lock:
                    self._look_proc = None
            self._set_preview(
                {
                    "state": "ready",
                    "page": page,
                    "shots": [
                        {"device": view.device.name, "file": shot.name} for view in seen.views for shot in view.shots
                    ],
                    "problems": seen.problems(),
                    "faint": list(dict.fromkeys(text for view in seen.views for text in view.faint))[:8],
                    "time": time.time(),
                }
            )
            return seen

    def _set_preview(self, preview: dict | None) -> None:
        with self._lock:
            changed = preview != self.preview
            self.preview = preview
        if changed:
            self._emit_state()

    def _track_browser(self, proc) -> None:
        with self._lock:
            self._look_proc = proc
            closed = self._closed
        if closed:
            kill_tree(proc, force=True)

    def preview_root(self) -> Path | None:
        """The folder the project's page is served from, for the preview server."""
        found = find_page(self.workspace)
        return found[0] if found else None
