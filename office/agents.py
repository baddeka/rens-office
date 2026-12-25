"""The office: an idea maker, two developers (backend and frontend), and a reviewer who checks their work.

`Office` is put together from one part per concern, each in its own module:

- core.py: the shared state, its events and log, the agents' bubbles, who may work when, stopping
- memory.py: what a project remembers between starts, in its .rens-office/ folder
- repo.py: the project's git repository
- build.py: tasks, fixes after a review, and accepting the work
- task_queue.py: the tasks waiting their turn
- questions.py: a developer's question to the user, and the answer
- changes.py: what the agents changed since the task began: showing it, throwing it away, bringing it back
- history.py: the accepted tasks: what each changed, undoing one, and bringing it back
- merging.py: putting a file together when an undone task and later work meet in it
- review.py: the checks, the look at the page, and checkren's verdict
- checks.py: which of the project's checks may run: those the office's agents didn't write wait for an OK
- ideas.py / styles.py: idearen's ideas and frontren's style directions
- autopilot.py: the work -> review -> fixes loop
- looking.py: the office's look at the project's page
- limits.py / uploads.py: the subscription's limits, and the files the user hands the agents
"""

from __future__ import annotations

from .autopilot import Autopilot
from .build import Building, rework_prompt
from .changes import Changes
from .checks import Checks
from .core import Busy, Desk, OfficeCore, file_names, shorten
from .history import History
from .ideas import Ideas
from .limits import Limits, limit_windows
from .looking import Looking
from .memory import LOG_FILE, OFFICE_DIR, PREVIEW_DIR, STATE_FILE, SUMMARY_FILE, UPLOADS_DIR, Memory, safe_file_name
from .questions import Questions
from .repo import Repo
from .review import Reviewing, fast_fail_verdict, touches_page, verdict_to_dict
from .settings import load_setting, save_setting
from .styles import Styles
from .task_queue import TaskQueue
from .team import DEVELOPER_TOOLS, DEVELOPERS, NAMES, ROLES, SKILLS_DIR, describe_tool, load_skills
from .uploads import Uploads


class Office(
    Building, TaskQueue, Questions, Changes, History, Reviewing, Checks, Ideas, Styles, Autopilot, Looking, Limits, Uploads,
    Memory, Repo, OfficeCore,
):
    """One project's office. Its parts share the state OfficeCore sets up; see the module notes above."""


# The office's public names, for code that imports them from here.
__all__ = [
    "Busy",
    "DEVELOPERS",
    "DEVELOPER_TOOLS",
    "Desk",
    "LOG_FILE",
    "NAMES",
    "OFFICE_DIR",
    "Office",
    "PREVIEW_DIR",
    "ROLES",
    "SKILLS_DIR",
    "STATE_FILE",
    "SUMMARY_FILE",
    "UPLOADS_DIR",
    "describe_tool",
    "fast_fail_verdict",
    "file_names",
    "limit_windows",
    "load_setting",
    "load_skills",
    "rework_prompt",
    "safe_file_name",
    "save_setting",
    "shorten",
    "touches_page",
    "verdict_to_dict",
]
