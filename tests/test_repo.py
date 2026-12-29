"""The project's git may be in use by someone else at the same moment: an editor, or an agent."""

import threading

import pytest

from office import repo
from reviewer.context import ContextError

from .test_office import fake_claude, make_office  # noqa: F401


@pytest.fixture
def office(fake_claude, tmp_path):  # noqa: F811
    office = make_office(tmp_path)
    office.start_task("a page")
    office.wait_idle()
    return office


def test_a_lock_that_goes_away_is_waited_for(office):
    lock = office.workspace / ".git" / "index.lock"
    lock.touch()
    threading.Timer(0.3, lock.unlink).start()

    office.accept()

    assert office.task is None and office.history[-1]["title"] == "a page"


def test_the_office_reads_what_git_says_whatever_language_the_computer_speaks(office, monkeypatch):
    monkeypatch.setenv("LANGUAGE", "ru")  # what git goes by on a computer that has a language set up
    office.workspace.joinpath("tell").write_text("#!/bin/sh\necho $LANGUAGE\n")

    assert office._git("-c", "alias.tell=!sh tell", "tell") == "en"


def test_a_folder_git_may_not_write_to_is_not_taken_for_a_lock(office, monkeypatch):
    said = "fatal: Unable to create '/x/.git/index.lock': Permission denied"

    def refuses(*args, **kwargs):
        raise ContextError(f"git add -A failed: {said}")

    monkeypatch.setattr(repo.context, "run_git", refuses)
    with pytest.raises(ContextError, match="Permission denied"):
        office._git("add", "-A")


def test_a_lock_that_stays_is_explained_and_nothing_is_lost(office, monkeypatch):
    monkeypatch.setattr(repo, "LOCK_WAITS", (0, 0))
    lock = office.workspace / ".git" / "index.lock"
    lock.touch()  # git was cut short here, by a power cut for example

    with pytest.raises(ContextError) as refused:
        office.accept()

    assert str(lock) in str(refused.value) and "git add" not in str(refused.value)
    assert office.task == "a page"
    lock.unlink()
    office.accept()
    assert office.task is None


def test_another_git_error_is_not_tried_again(office):
    with pytest.raises(ContextError, match="no-such-command"):
        office._git("no-such-command")
