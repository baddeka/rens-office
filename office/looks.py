"""How the pixel office looks: the four agents, and the room. The user's own pick, kept with their
other settings.

The page asks for both the first time someone opens the office: the agents, then the room. After
that, each agent's card changes its look, and a button under the office decorates the room. Shirts
stay each agent's color, which the page uses to tell them apart. The colors and drawings behind
these names are in static/scene.js.
"""

from __future__ import annotations

from pathlib import Path

from .settings import load_setting
from .team import ROLES

SETTING = "looks"
STYLES = ("headphones", "tuft", "buns", "beanie", "short", "long")
HAIR = ("black", "brown", "auburn", "ginger", "blonde", "teal", "pink", "silver")
SKIN = ("light", "fair", "medium", "tan", "deep")

ROOM_SETTING = "room"
WALLS = ("sky", "mint", "peach", "lavender", "cream", "night")
FLOORS = ("oak", "walnut", "tiles", "carpet")
ARTS = ("landscape", "abstract", "moon")
EXTRAS = ("plant", "rug", "cat")  # each one there or not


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


def clean_room(value) -> dict:
    """The room as the page sent it, checked; ValueError for anything else."""
    if not (
        isinstance(value, dict)
        and value.get("wall") in WALLS
        and value.get("floor") in FLOORS
        and value.get("art") in ARTS
        and all(isinstance(value.get(extra), bool) for extra in EXTRAS)
    ):
        raise ValueError("bad room")
    return {"wall": value["wall"], "floor": value["floor"], "art": value["art"], **{e: value[e] for e in EXTRAS}}


def load_room(file: Path | None) -> dict | None:
    """The saved room; None when the user has not decorated it yet."""
    saved = load_setting(file, ROOM_SETTING)
    if saved is None:
        return None
    try:
        return clean_room(saved)
    except ValueError:
        return None
