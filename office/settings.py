"""The user's own settings, kept between starts in one small JSON file: the agents' models, the language."""

from __future__ import annotations

import json
import threading
from pathlib import Path


def load_setting(file: Path | None, key: str):
    """One setting from the user's settings file, or None when there is none or it can't be read."""
    if file is None:
        return None
    try:
        saved = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return saved.get(key) if isinstance(saved, dict) else None


_SETTINGS_LOCK = threading.Lock()  # the models and the language are saved from different threads


def save_setting(file: Path, key: str, value) -> None:
    """Writes one setting into the user's settings file, keeping the others."""
    with _SETTINGS_LOCK:
        try:
            saved = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            saved = {}
        saved = saved if isinstance(saved, dict) else {}
        saved[key] = value
        file.write_text(json.dumps(saved, indent=2, ensure_ascii=False), encoding="utf-8")
