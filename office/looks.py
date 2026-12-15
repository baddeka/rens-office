"""How the four agents look in the pixel office: the user's own pick, kept with their other settings.

The page asks for it the first time someone opens the office, and from any agent's card after that.
Shirts stay each agent's color, which the page uses to tell them apart; the rest is the user's.
The colors behind these names are in static/scene.js.
"""

from __future__ import annotations

from pathlib import Path

from .settings import load_setting
from .team import ROLES

SETTING = "looks"
STYLES = ("headphones", "tuft", "buns", "beanie", "short", "long")
HAIR = ("black", "brown", "auburn", "ginger", "blonde", "teal", "pink", "silver")
SKIN = ("light", "fair", "medium", "tan", "deep")


def clean_looks(value) -> dict:
    """The looks as the page sent them, one per agent, checked; ValueError for anything else."""
    if not isinstance(value, dict) or not value or set(value) - set(ROLES):
        raise ValueError("unknown agents")
    looks = {}
    for role, look in value.items():
        if not (
            isinstance(look, dict)
            and look.get("style") in STYLES
            and look.get("hair") in HAIR
            and look.get("skin") in SKIN
        ):
            raise ValueError(f"bad look for {role}")
        looks[role] = {"style": look["style"], "hair": look["hair"], "skin": look["skin"]}
    return looks


def load_looks(file: Path | None) -> dict | None:
    """The saved looks; None when there are none yet, which is the user's first time."""
    saved = load_setting(file, SETTING)
    if saved is None:
        return None
    try:
        return clean_looks(saved)
    except ValueError:
        return None  # from a version with other options: ask again rather than fail
