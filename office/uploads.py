"""Files the user hands the agents: kept in the project's .rens-office/uploads/, never committed."""

from __future__ import annotations

import base64
import binascii
import itertools
import os
from pathlib import Path

from .memory import UPLOADS_DIR, is_file_name, safe_file_name

MAX_UPLOAD_BYTES = 20 * 1024 * 1024


class Uploads:
    """Saving an uploaded file, and naming the attached ones in an agent's prompt."""

    def save_upload(self, name: str, data) -> str:
        """Keeps a file the user hands the agents, sent as base64; returns its name in the uploads folder."""
        try:
            content = base64.b64decode(data, validate=True)
        except (binascii.Error, TypeError, ValueError):
            raise ValueError(self._t("bad_upload")) from None
        if len(content) > MAX_UPLOAD_BYTES:
            raise ValueError(self._t("upload_too_big", mb=MAX_UPLOAD_BYTES // 2**20))
        folder = self.workspace / UPLOADS_DIR
        stem, suffix = os.path.splitext(safe_file_name(name))
        try:
            folder.mkdir(parents=True, exist_ok=True)
            for n in itertools.count(1):
                target = folder / (f"{stem}{suffix}" if n == 1 else f"{stem} ({n}){suffix}")
                try:
                    file = target.open("xb")  # never replaces a file, not even with two uploads at once
                except FileExistsError:
                    continue
                try:
                    with file:
                        file.write(content)
                except OSError:
                    target.unlink(missing_ok=True)  # half a file would pass for the whole one
                    raise
                return target.name
        except OSError as e:
            # A full disk or a locked folder: the page says so instead of a server error.
            raise ValueError(self._t("upload_failed", name=stem + suffix, error=e.strerror or e)) from None

    def _attachments(self, files) -> list[Path]:
        """The uploaded files a task or a topic names, each checked to be in the uploads folder."""
        if not files:
            return []
        folder = self.workspace / UPLOADS_DIR
        if not isinstance(files, list) or not all(
            isinstance(name, str) and is_file_name(name) and os.path.isfile(folder / name) for name in files
        ):
            raise ValueError(self._t("missing_upload"))
        return [folder / name for name in files]

    def _files_note(self, key: str, files: list[Path]) -> str:
        """Where the attached files are, for the agent's prompt; Claude Code's Read wants full paths."""
        if not files:
            return ""
        return "\n\n" + self._t(key, files="\n".join(f"- {path}" for path in files))
