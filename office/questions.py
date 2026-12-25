"""A developer's question to the user, asked before it builds the wrong thing.

Claude Code runs headless here, so nobody can answer in the middle of a run. A developer that needs
the user to choose ends its message with a question block and stops; the page shows the question with
its options, and the answer goes on in the same conversation. With the autopilot on nobody is there
to answer, so the developers are told to decide for themselves.
"""

from __future__ import annotations

import re
import secrets

from .core import shorten
from .team import NAMES

MAX_OPTIONS = 6
MAX_LABEL = 80
# The block may be the last thing in the message with its closing fence forgotten.
QUESTION = re.compile(r"^[ \t]*```question[ \t]*\n(.*?)(?:^[ \t]*```[ \t]*$|\Z)", re.S | re.M)
OPTION = re.compile(r"(?:[-*•]|\d+[.)])\s+(.+)")
ABOUT = re.compile(r":\s+|\s+[—–-]\s+")  # what parts an option's name from what it means


def split_question(text: str) -> tuple[str, dict | None]:
    """An agent's message without the question block in it, and the question, if it asked one:
    {"text", "options": [{"label", "about"}]}."""
    text = text.replace("\r\n", "\n")
    blocks = list(QUESTION.finditer(text))
    if not blocks:
        return text, None
    asked, options = [], []
    for line in blocks[-1][1].splitlines():
        line = line.replace("**", "").strip()
        if option := OPTION.fullmatch(line):
            label, *about = ABOUT.split(option[1], maxsplit=1)
            if len(label) > MAX_LABEL:
                label, about = option[1], []
            options.append({"label": label, "about": about[0] if about else ""})
        elif line:
            asked.append(line)
    rest = QUESTION.sub("", text).strip()
    if not asked:
        return rest, None
    return rest, {"text": " ".join(asked), "options": options[:MAX_OPTIONS]}


class Questions:
    """Putting a developer's question to the user, and taking the answer back to it."""

    def _ask(self, developer: str, question: dict) -> None:
        with self._lock:
            self.question = {**question, "agent": developer, "id": secrets.token_hex(4)}
            self._show_question()
        options = "".join(f"\n- {o['label']}" + (f": {o['about']}" if o["about"] else "") for o in question["options"])
        self._log_entry(developer, "question", question["text"] + options)
        self._emit_state()
        self._notice("question", developer, "notice_question", name=NAMES[developer], question=question["text"])

    def _show_question(self) -> None:
        """Puts the open question in its developer's bubble; called under the lock."""
        developer = self.question["agent"]
        self.agents[developer]["status"] = "asking"
        self.agents[developer]["bubble"] = shorten(self.question["text"])
        self._bubble_src[developer] = None

    def _drop_question(self) -> None:
        """The work went on another way (a new task, accepted, thrown away); called under the lock."""
        if self.question is None:
            return
        developer, self.question = self.question["agent"], None
        if self.agents[developer]["status"] == "asking":
            self.agents[developer]["status"] = "idle"
            self._phrase(developer, "dev_waiting")

    def answer(self, question_id, text: str) -> None:
        """Takes the user's answer to the developer who asked; an empty one leaves the choice to it."""
        with self._lock:
            question = self.question
            if question is None or question["id"] != question_id:
                raise ValueError(self._t("no_question"))
            self._busy_check()
            developer = question["agent"]
            self._desk_free(developer)
            text = text.strip()
            self.question = None
            self.agents[developer]["status"] = "working"
            self._phrase(developer, "reading_answer")
            prompt = self._t("answer_prompt", question=question["text"], answer=text or self._t("you_decide"))
            run = self._prepare(developer, prompt, with_task=True)
        said = self._t("log_answer", name=NAMES[developer], answer=text) if text else self._t("log_you_decide", name=NAMES[developer])
        self._log_entry("user", "answer", said)
        self._emit_state()
        self._start(self._work, developer, run)
