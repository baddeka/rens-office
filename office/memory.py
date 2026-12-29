"""What a project remembers between starts, in its .rens-office/ folder: the task, the verdict, the
ideas, the styles, the last look at the page, the accepted work and the log, plus a summary to read."""

from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

from reviewer import context

from .checks import checks_digest
from .designer import StylesError, parse_styles
from .team import DEVELOPERS, MAX_ROUNDS, NAMES

# The office's own folder in a project, excluded above, so never committed or reviewed: what it
# remembers between starts, and the files the user hands the agents. The agents get those files'
# paths, and the developers copy in what the project needs.
OFFICE_DIR = Path(".rens-office")
UPLOADS_DIR = OFFICE_DIR / "uploads"
# The office's own look at the project's page: its screenshots, replaced by each new look.
PREVIEW_DIR = OFFICE_DIR / "preview"

STATE_FILE = OFFICE_DIR / "state.json"
LOG_FILE = OFFICE_DIR / "log.jsonl"
SUMMARY_FILE = OFFICE_DIR / "summary.md"

FORBIDDEN = re.compile(r'[<>:"|?*\x00-\x1f]')  # in a file name on Windows
# Names Windows will not create, whatever the extension.
WINDOWS_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{n}" for n in range(1, 10)), *(f"LPT{n}" for n in range(1, 10))}

LOG_LIMIT = 500


class Memory:
    """Saving and loading the project's state, and the notes a fresh conversation starts from."""

    def _remembered(self) -> dict:
        """What the project keeps between starts. Statuses and bubbles are left out: they describe
        work in progress, and nothing is in progress when the office opens a project."""
        return {
            "version": 1,
            "baseline": self.baseline,
            "start": self.start,
            "thrown": self.thrown,
            "task": self.task,
            "task_title": self.task_title,
            "unfinished": self.unfinished,
            "queue": self.queue,
            "question": self.question,
            "verdict": self.verdict,
            "owner": self.owner,
            "reply": self.desks[self.owner].reply,
            "topic": self.topic,
            "ideas": self.ideas,
            "styles": self.styles,
            # A look in progress is not worth remembering: the one before it is.
            "preview": self.preview if self.preview and self.preview["state"] == "ready" else None,
            "history": self.history,
            "cost_usd": round(self.cost_usd, 4),
            "max_rounds": self.autopilot["max_rounds"],
            "checks": self.checks_decision,
        }

    def _save_state(self) -> None:
        """Writes the project's state and its summary, only when they changed."""
        with self._lock:
            data = json.dumps(self._remembered(), ensure_ascii=False, indent=1)
            if data == self._saved:
                return
            self._saved = data
            self._keep(lambda: write_file(self.workspace / STATE_FILE, data))
            self._keep(lambda: write_file(self.workspace / SUMMARY_FILE, self._summary()))

    def _keep(self, write) -> None:
        # A disk that refuses a write must not stop the office; the work itself is in git.
        try:
            write()
        except OSError as e:
            print(f"Rens Office: could not save to {self.workspace / OFFICE_DIR}: {e}", file=sys.stderr)

    def _load_state(self) -> None:
        """Picks the project up where it was left: the task, its verdict, the ideas and the log."""
        try:
            saved = json.loads((self.workspace / STATE_FILE).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            saved = None
        if isinstance(saved, dict):
            self.baseline = self._commit_or_none(saved.get("baseline"))
            if self.baseline:
                # A task, its verdict and the reply only mean something against the change since the baseline.
                self.task = _text(saved.get("task"))
                self.task_title = _text(saved.get("task_title"))
                self.verdict = _verdict(saved.get("verdict"))
                self.owner = saved.get("owner") if saved.get("owner") in DEVELOPERS else "backend"
                self.desks[self.owner].reply = _text(saved.get("reply") or saved.get("worker_reply"))
                self.start = self._commit_or_none(saved.get("start")) if self.task else None
                self.question = _question(saved.get("question")) if self.task else None
                if self.question:
                    self._show_question()
                self.unfinished = _text(saved.get("unfinished")) if self.task else None
                if self.unfinished:
                    self._phrase(self.owner, "cut_short")
                self.thrown = self._thrown(saved.get("thrown")) if not self.task else None
            # The queue waits for the user's word: opening a project must not set the agents to work.
            self.queue = _queue(saved.get("queue"))
            self.topic = _text(saved.get("topic"))
            self.ideas = _ideas(saved.get("ideas")) if self.topic else None
            self.styles = _styles(saved.get("styles"))
            self.preview = _preview(saved.get("preview"), self.workspace / PREVIEW_DIR)
            self.history = [done for done in saved.get("history") or [] if _done(done)]
            cost = saved.get("cost_usd")
            self.cost_usd = float(cost) if isinstance(cost, (int, float)) else 0.0
            rounds = saved.get("max_rounds")
            if isinstance(rounds, int) and 1 <= rounds <= MAX_ROUNDS:
                self.autopilot["max_rounds"] = rounds
            if "checks" in saved:
                self.checks_decision = _checks_decision(saved["checks"])
            else:
                # Saved before the office asked about checks: it has been running them, so they stay allowed.
                self.checks_decision = {"digest": checks_digest(self._project_checks()), "allowed": True}
        self._log.extend(_read_log(self.workspace / LOG_FILE))
        self._saved = json.dumps(self._remembered(), ensure_ascii=False, indent=1)

    def _commit_or_none(self, sha) -> str | None:
        if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{7,64}", sha):
            return None
        try:
            self._git("cat-file", "-e", f"{sha}^{{commit}}")
        except context.ContextError:
            return None  # the history was rewritten since; the next task starts a new baseline
        return sha

    def _thrown(self, value) -> dict | None:
        """The work last thrown away, if git still has it to bring back."""
        ok = (
            isinstance(value, dict)
            and all(isinstance(value.get(k), str) for k in ("title", "task", "ref", "tree"))
            and value.get("owner") in DEVELOPERS
            and isinstance(value.get("time"), (int, float))
            and isinstance(value.get("aside"), list)
            and all(_inside(path) for path in value["aside"])
            and self._commit_or_none(value.get("commit")) is not None
        )
        if not ok:
            return None
        return {
            **value,
            "verdict": _verdict(value.get("verdict")),
            "reply": _text(value.get("reply")),
            "unfinished": _text(value.get("unfinished")),
            "question": _question(value.get("question")),
            "start": self._commit_or_none(value.get("start")),
        }

    def _summary(self) -> str:
        """Where the project stands, for the person who opens the folder."""
        lines = [
            f"# {self._t('summary_title', project=self.workspace.name)}",
            "",
            self._t("summary_updated", time=_when(time.time())),
            "",
            f"## {self._t('summary_done')}",
        ]
        lines += [
            f"- {_when(done['time'])} · {done['title']}{_by(done)}" + (f" · {self._t('summary_undone')}" if done.get("undone") else "")
            for done in self.history
        ] or [self._t("summary_nothing_done")]
        lines += ["", f"## {self._t('summary_now')}"]
        lines += [f"**{self.task_title}**", "", self.task] if self.task else [self._t("summary_no_task")]
        if self.unfinished:
            lines += ["", self._t("summary_unfinished", name=NAMES[self.owner])]
        if self.question:
            lines += ["", self._t("notice_question", name=NAMES[self.question["agent"]], question=self.question["text"])]
        if self.queue:
            lines += ["", f"## {self._t('summary_queue')}"]
            lines += [f"{n}. {item['title']} ({NAMES[item['developer']]})" for n, item in enumerate(self.queue, 1)]
        if self.verdict:
            state = "sent" if self.verdict.get("sent") else "approved" if self.verdict["approved"] else "rejected"
            lines += ["", f"## {self._t('summary_review_' + state)}", self.verdict["summary"]]
            lines += [_issue_line(issue) for issue in self.verdict["issues"]]
        if self.ideas:
            lines += ["", f"## {self._t('summary_ideas', topic=self.topic)}"]
            lines += [
                f"- {idea['title']}"
                + (f" ({self._t('summary_idea_handed', name=NAMES[idea['developer']])})" if idea["handed"] else "")
                for idea in self.ideas
            ]
        return "\n".join(lines) + "\n"

    def _project_context(self, with_task: bool) -> str:
        """For an agent starting a fresh conversation in a project with a past: what was done, and
        for a rework the task and its notes. Nothing for a project without one."""
        notes = []
        if done_tasks := [done for done in self.history if not done.get("undone")]:
            notes += [self._t("context_done"), *(f"- {done['title']}{_by(done)}" for done in done_tasks)]
        if with_task and self.task:
            notes += [self._t("context_task", task=self.task)]
        if not notes:
            return ""
        return self._t("project_context", notes="\n".join(notes)) + "\n\n"


def safe_file_name(name: str) -> str:
    """`name` as a plain file name: no folders, nothing Windows refuses, not too long."""
    base = re.split(r"[\\/]", name)[-1]
    base = FORBIDDEN.sub("_", base).strip(" ").rstrip(".")
    stem, suffix = os.path.splitext(base)
    if stem.upper() in WINDOWS_RESERVED:
        stem = f"_{stem}"
    return _cut(stem, 100) + _cut(suffix, 20) or "file"


def is_file_name(name: str) -> bool:
    """Whether `name` can only be a file in the folder it is looked for in, never a path out of it."""
    return name.strip(". ") != "" and not re.search(r"[\\/]", name) and not FORBIDDEN.search(name)


def safe_folder_name(name: str) -> str:
    """A project's name as its folder's name, or "" if nothing is left of it. A slash becomes a dash,
    and a dot in front goes: the project list leaves hidden folders out."""
    base = re.sub(r"\s*[\\/]+\s*", "-", name)
    base = _cut(FORBIDDEN.sub("_", base).lstrip(" .-"), 60).rstrip(" .")
    return f"_{base}" if base.split(".")[0].upper() in WINDOWS_RESERVED else base


def _cut(text: str, limit: int) -> str:
    """The start of `text`: at most `limit` characters, and 200 bytes, which is what Linux counts a name in."""
    return text[:limit].encode("utf-8", "ignore")[:200].decode("utf-8", "ignore")


def write_file(path: Path, text: str) -> None:
    """Replaces a file in one step, so a crash halfway leaves the old one, not half of the new.
    Makes the folder it goes in, but not a project's folder that the user has deleted."""
    path.parent.mkdir(exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8", errors="replace")
    os.replace(temporary, path)


def append_line(path: Path, line: str) -> None:
    path.parent.mkdir(exist_ok=True)
    with path.open("a", encoding="utf-8", errors="replace") as f:
        f.write(line + "\n")


def _read_log(path: Path) -> list[dict]:
    """The last LOG_LIMIT entries of a project's log; a log that grew far past that is cut back."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    entries = []
    for line in lines[-LOG_LIMIT:]:
        try:
            entry = json.loads(line)
        except ValueError:
            continue  # a line cut short when the office was killed mid-write
        if isinstance(entry, dict) and all(isinstance(entry.get(k), str) for k in ("agent", "kind", "text")) \
                and isinstance(entry.get("time"), (int, float)):
            if entry["agent"] == "worker":
                entry["agent"] = "backend"  # logged before there were two developers, like the choices
            entries.append(entry)
    if len(lines) > 2 * LOG_LIMIT:
        try:
            write_file(path, "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in entries))
        except OSError:
            pass  # it is read the same way next time
    return entries


def _inside(path) -> bool:
    """Whether `path` is a relative path that stays inside the folder it is taken from."""
    return isinstance(path, str) and bool(path) and not Path(path).is_absolute() and ".." not in Path(path).parts


def _text(value) -> str | None:
    return value if isinstance(value, str) and value else None


def _verdict(value) -> dict | None:
    ok = (
        isinstance(value, dict)
        and isinstance(value.get("approved"), bool)
        and isinstance(value.get("summary"), str)
        and isinstance(value.get("reasons"), list)
        and isinstance(value.get("checks"), list)
        and isinstance(value.get("issues"), list)
        and all(_issue(issue) for issue in value["issues"])
    )
    return value if ok else None


def _issue(value) -> bool:
    return (
        isinstance(value, dict)
        and value.get("severity") in ("critical", "major", "minor", "nit")
        and all(isinstance(value.get(k), str) for k in ("file", "title", "explanation", "suggestion"))
        and isinstance(value.get("line"), int)
    )


def _ideas(value) -> list[dict] | None:
    if not isinstance(value, list):
        return None
    ideas = [
        # Ideas saved before there were two developers name neither a developer nor an interface.
        {"developer": "backend", "ui": "", **idea}
        for idea in value
        if isinstance(idea, dict)
        and all(isinstance(idea.get(k), str) for k in ("title", "pitch", "why", "task"))
        and idea.get("scope") in ("small", "medium", "large")
        and idea.get("developer", "backend") in DEVELOPERS
        and isinstance(idea.get("ui", ""), str)
        and isinstance(idea.get("recommended"), bool)
        and isinstance(idea.get("handed"), bool)
    ]
    return ideas or None


def _queue(value) -> list[dict]:
    """The tasks that were waiting, as they were saved."""
    return [
        {"idea": None, **item}
        for item in (value if isinstance(value, list) else [])
        if isinstance(item, dict)
        and all(isinstance(item.get(k), str) and item[k] for k in ("id", "text", "title"))
        and item.get("developer") in DEVELOPERS
        and isinstance(item.get("files"), list)
        and all(isinstance(name, str) for name in item["files"])
        and isinstance(item.get("idea"), (str, type(None)))
    ]


def _question(value) -> dict | None:
    """A developer's open question, as it was saved."""
    ok = (
        isinstance(value, dict)
        and all(isinstance(value.get(k), str) and value[k] for k in ("id", "text"))
        and value.get("agent") in DEVELOPERS
        and isinstance(value.get("options"), list)
        and all(isinstance(o, dict) and isinstance(o.get("label"), str) and isinstance(o.get("about"), str) for o in value["options"])
    )
    return value if ok else None


def _preview(value, folder: Path) -> dict | None:
    """The last look as it was saved, if its screenshots are still there."""
    if not isinstance(value, dict) or not isinstance(value.get("page"), str):
        return None
    shots = value.get("shots")
    if not isinstance(shots, list) or not shots:
        return None
    for shot in shots:
        ok = isinstance(shot, dict) and isinstance(shot.get("device"), str) and isinstance(shot.get("file"), str)
        if not ok or safe_file_name(shot["file"]) != shot["file"] or not (folder / shot["file"]).is_file():
            return None
    lists = {key: value.get(key) for key in ("problems", "faint")}
    if not all(isinstance(found, list) and all(isinstance(text, str) for text in found) for found in lists.values()):
        return None
    saved = value.get("time")
    return {
        "state": "ready",
        "page": value["page"],
        "shots": [{"device": shot["device"], "file": shot["file"]} for shot in shots],
        **lists,
        "time": saved if isinstance(saved, (int, float)) else 0,
    }


def _styles(value) -> dict | None:
    """frontren's saved style directions, checked like a fresh answer; None if they no longer hold."""
    if not isinstance(value, dict) or not isinstance(value.get("directions"), list):
        return None
    try:
        directions, best = parse_styles({"directions": value["directions"], "recommended": value.get("recommended", 0)})
    except StylesError:
        return None
    if len(directions) != len(value["directions"]):
        return None  # a direction was dropped, so the chosen index may point at another one
    chosen = value.get("chosen")
    brief = value.get("brief")
    return {
        "brief": brief if isinstance(brief, str) else "",
        "directions": directions,
        "recommended": best,
        "chosen": chosen if isinstance(chosen, int) and 0 <= chosen < len(directions) else None,
    }


def _checks_decision(value) -> dict | None:
    ok = (
        isinstance(value, dict)
        and isinstance(value.get("digest"), str)
        and re.fullmatch(r"[0-9a-f]{64}", value["digest"]) is not None
        and isinstance(value.get("allowed"), bool)
    )
    return {"digest": value["digest"], "allowed": value["allowed"]} if ok else None


def _done(value) -> bool:
    return (
        isinstance(value, dict)
        and isinstance(value.get("title"), str)
        and isinstance(value.get("commit"), str)
        and isinstance(value.get("time"), (int, float))
        and value.get("by", "backend") in DEVELOPERS
    )


def _by(done: dict) -> str:
    """Who built an accepted task, for the notes: entries from before two developers have no `by`."""
    return f" ({NAMES[done['by']]})" if "by" in done else ""


def _when(timestamp: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(timestamp))


def _issue_line(issue: dict) -> str:
    where = f"{issue['file']}:{issue['line']}" if issue["line"] else issue["file"]
    return f"- [{issue['severity']}] {where + ' ' if where else ''}{issue['title']}"
