"""Putting a file together from two sides' changes, where git gives up too early.

Git calls it a conflict when two changes only touch, though each has lines of its own. That is how
tasks usually meet: every one adds its function, its test or its styles right below the one before.
So the files git leaves open are put together here, line by line. It still takes a person when both
sides changed the same lines, or when one side added to the very lines the other took out.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from pathlib import Path

from reviewer import context

# Blank lines count as part of the line below them. On their own they all look alike, and the gap
# above one function could be taken for the gap above another.
LINE = re.compile(rb"(?:[ \t\r]*\n)*[^\n]*\n")
PARTS = re.compile(rb"((?:[ \t\r]*\n)*)([ \t]*)(.*)")  # the blank lines, the indent, the text
# What only goes on with something begun above it: a closing bracket or tag, another branch.
GOES_ON = re.compile(rb"[)\]}]|</|(?:else|elif|except|finally|catch)\b")
REGULAR_FILES = {"100644", "100755"}

Edit = tuple[int, int, list[bytes]]  # from which line to which, and the lines that stand there now


def lines_of(text: bytes) -> list[bytes]:
    if text and not text.endswith(b"\n"):
        text += b"\r\n" if b"\r\n" in text else b"\n"
    return LINE.findall(text)


def begins_anew(line: bytes, above: bytes) -> bool:
    """Whether a line begins something of its own, like the next function or the next import, and
    doesn't go on with the piece that began at the line `above`."""
    _, indent, text = PARTS.match(line).groups()
    return len(indent) <= len(PARTS.match(above)[2]) and not GOES_ON.match(text)


def stands_alone(line: bytes) -> bool:
    """Whether a piece that starts with this line can go before or after others like it: a function,
    a paragraph, a rule of styles. There is a blank line above it, and it is not inside of anything."""
    gap, indent, text = PARTS.match(line).groups()
    return bool(gap) and not indent and not GOES_ON.match(text)


def edits(base: list[bytes], side: list[bytes]) -> list[Edit]:
    """What one side did to `base`. Pieces taken out in a row are an edit each."""
    changes: list[Edit] = []
    for tag, start, end, a, b in SequenceMatcher(None, base, side).get_opcodes():
        if tag == "equal":
            continue
        if tag == "delete":
            for n in range(start + 1, end):
                if begins_anew(base[n], base[start]):
                    changes.append((start, n, []))
                    start = n
        changes.append((start, end, side[a:b]))
    return changes


def fits(old: list[bytes], above: Edit, below: Edit) -> bool:
    """Whether the new lines of an edit can stand right below the other side's edit."""
    (first, border, added), (_, end, lines) = above, below
    if first < border:
        if begins_anew(lines[0], old[first]):
            return True
        return end > border and not begins_anew(old[border], old[first])  # so did the line it replaces
    return not added or (stands_alone(lines[0]) and lines[0] != added[0])


def put_together(base: bytes, ours: bytes, theirs: bytes) -> bytes | None:
    """`base` with the changes of both sides, or None if that takes a person."""
    if any(b"\0" in text for text in (base, ours, theirs)):
        return None  # not a text
    old = lines_of(base)
    mine = edits(old, lines_of(ours))
    changes = mine + [edit for edit in edits(old, lines_of(theirs)) if edit not in mine]
    # Of two additions at one place, the one that goes on with what is above it comes first.
    changes.sort(key=lambda edit: (edit[0], edit[1], bool(edit[2]) and stands_alone(edit[2][0])))
    merged: list[bytes] = []
    above: Edit = (0, 0, [])
    for start, end, lines in changes:
        if start < above[1]:
            return None  # the same lines
        if start == above[1] and lines and not fits(old, above, (start, end, lines)):
            return None  # its lines may only make sense with the other's
        merged += old[above[1]:start] + lines
        above = (start, end, lines)
    text = b"".join(merged + old[above[1]:])
    return text if ours.endswith(b"\n") else re.sub(rb"\r?\n\Z", b"", text)


def settle(repo: Path) -> list[str] | None:
    """Puts together the files a merge left open in `repo`, and says which they were; None, with
    the merge still open, if that takes a person."""
    modes: dict[str, dict[str, str]] = {}
    for entry in filter(None, context.run_git(repo, "ls-files", "--unmerged", "-z").split("\0")):
        about, path = entry.split("\t", 1)
        mode, _, stage = about.split(" ")
        modes.setdefault(path, {})[stage] = mode
    for path, stages in modes.items():
        if len(stages) < 3 or len(set(stages.values())) > 1 or not REGULAR_FILES.issuperset(stages.values()):
            return None  # one side deleted the file, or it is not one: a link, say
        copies = context.run_git(repo, "checkout-index", "--stage=all", "--temp", "-z", "--", path).split("\t")[0]
        text = put_together(*((repo / copy).read_bytes() for copy in copies.split(" ")))
        if text is None:
            return None
        (repo / path).write_bytes(text)
        context.run_git(repo, "update-index", "--", path)
    return list(modes)
