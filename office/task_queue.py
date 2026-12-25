"""The queue: tasks waiting their turn, each one a change of its own.

A task starts when the one before it is accepted, so every task gets its own commit and can be undone
without the others. With the autopilot on, approved work is accepted by the office itself while tasks
are waiting; the last one waits for the user, as always. The queue doesn't start by itself when a
project opens or after work was thrown away: the user may want to look, or bring that work back.
"""

from __future__ import annotations

import secrets

from reviewer.context import ContextError

from .core import file_names, shorten
from .team import DEVELOPERS, NAMES

MAX_QUEUE = 20


class TaskQueue:
    """Putting tasks in line, changing the line, and starting the next one."""

    def add_to_queue(self, text: str, developer: str = "backend", files=None) -> None:
        text = text.strip()
        if not text:
            raise ValueError(self._t("empty_task"))
        if developer not in DEVELOPERS:
            raise ValueError(self._t("bad_developer"))
        attachments = self._attachments(files)
        self._enqueue(
            {"text": text, "title": shorten(text, 60), "developer": developer, "files": [f.name for f in attachments]}
        )
        self._log_entry("user", "queued", self._t("log_queued", name=NAMES[developer], text=text) + file_names(attachments))
        self._emit_state()
        self._queue_step()

    def _enqueue(self, item: dict) -> None:
        with self._lock:
            if len(self.queue) >= MAX_QUEUE:
                raise ValueError(self._t("queue_full", max=MAX_QUEUE))
            if not self.queue:
                self.queue_on = True  # nobody is ahead: it starts as soon as the office is free
            self.queue.append({"id": secrets.token_hex(4), "idea": None, "files": [], **item})

    def _place(self, task_id) -> int:
        """Where a task stands in the queue, by its id: places shift while the page is being read."""
        for n, item in enumerate(self.queue):
            if item["id"] == task_id:
                return n
        raise ValueError(self._t("not_in_queue"))

    def remove_from_queue(self, task_id) -> None:
        with self._lock:
            item = self.queue.pop(self._place(task_id))
            for idea in self.ideas or []:
                if idea["title"] == item["idea"]:
                    idea["handed"] = False  # it can go to a developer again
        self._log_entry("user", "queued", self._t("log_unqueued", title=item["title"]))
        self._emit_state()

    def move_up_in_queue(self, task_id) -> None:
        with self._lock:
            n = self._place(task_id)
            if n:
                self.queue[n - 1], self.queue[n] = self.queue[n], self.queue[n - 1]
        self._emit_state()

    def start_queue(self) -> None:
        """Starts the next task now, when the queue waits for the user's word."""
        with self._lock:
            self._busy_check()
            if self.task is not None:
                raise ValueError(self._t("finish_first"))
            if not self.queue:
                raise ValueError(self._t("queue_empty"))
            self._desk_free(self.queue[0]["developer"])
            self.queue_on = True
        self._queue_step()

    def _queue_step(self) -> None:
        """Starts the next task, if the queue is moving and nothing else is under way."""
        with self._lock:
            if self.queue and self.autopilot["halted"] == "approved":
                self.autopilot["halted"] = None  # it stopped only because nothing was waiting
        self._autopilot_step()
        with self._lock:
            if not self.queue or not self.queue_on or self.task is not None or self._building() or self._closed:
                return
            if self.agents[self.queue[0]["developer"]]["status"] == "thinking":
                return  # frontren is looking for a style; the task starts when the search ends
            item = self.queue.pop(0)
            try:
                self.start_task(
                    item["text"], item["developer"], title=item["title"], from_idea=item["idea"] is not None, files=item["files"]
                )
            except (ValueError, ContextError) as e:
                # An attached file is gone, or git refused: the task stays first, and the user decides.
                self.queue.insert(0, item)
                self.queue_on = False
                problem = str(e)
            else:
                problem = None
                for idea in self.ideas or []:
                    if idea["title"] == item["idea"]:
                        idea["start"] = self.start  # so throwing the work away frees the idea again
        if problem:
            self._log_entry("office", "error", self._t("queue_stuck", title=item["title"], error=problem))
            self._notice("problem", "office", "queue_stuck", title=item["title"], error=problem)
        self._emit_state()
