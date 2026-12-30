"""Projects as people really have them: git hooks, signed commits, worktrees, repositories inside."""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from office import projects as projects_module
from office.agents import Busy, Office
from office.repo import HookRefused
from reviewer.context import ContextError, collect_diff

from .test_office import fake_claude, make_office  # noqa: F401 (a fixture)
from .test_projects import projects  # noqa: F401 (a fixture)


def git(folder, *args):
    done = subprocess.run(
        ["git", "-c", "user.name=T", "-c", "user.email=t@example.com", *args], cwd=folder, capture_output=True, text=True, check=True
    )
    return done.stdout.strip()


@pytest.fixture
def ws(tmp_path):
    """A repository the user already has, where the office will open."""
    folder = tmp_path / "ws"
    folder.mkdir()
    git(folder, "init", "-q")
    (folder / "app.py").write_text("print(1)\n")
    git(folder, "add", "-A")
    git(folder, "commit", "-qm", "first")
    return folder


def hook(folder, name, script):
    file = folder / ".git" / "hooks" / name
    file.write_text(f"#!/bin/sh\n{script}\n")
    file.chmod(0o755)


def do(office, task):
    office.start_task(task)
    office.wait_idle()


def committed(folder, commit="HEAD"):
    return git(folder, "ls-tree", "-r", "--name-only", commit).splitlines()


def test_a_hook_has_its_say_on_accepted_work_alone(fake_claude, ws, tmp_path):  # noqa: F811
    hook(ws, "pre-commit", "if git show :a.txt | grep -q bad; then echo 'a.txt: no bad words'; exit 1; fi")
    hook(ws, "commit-msg", "echo 'type must be one of feat, fix'; exit 1")  # say, commitlint
    (ws / "app.py").write_text("print(2)\n")
    office = make_office(tmp_path)
    do(office, "write a.txt: bad")

    with pytest.raises(HookRefused, match="pre-commit"):
        office.accept()

    state = office.snapshot()
    assert state["task"] and not state["history"] and state["agents"]["reviewer"]["status"] == "rejected"
    assert "no bad words" in state["verdict"]["issues"][0]["explanation"]
    office.send_rework()  # what the hook said goes back to the developer
    office.wait_idle()
    assert "no bad words" in fake_claude()[-1]["prompt"]
    (ws / "a.txt").write_text("good\n")
    office.accept()
    assert git(ws, "show", "HEAD:a.txt") == "good"


def test_the_autopilot_sends_the_work_back_when_a_hook_refuses(fake_claude, ws, tmp_path, monkeypatch):  # noqa: F811
    hook(ws, "pre-commit", "[ -e checked ] || { echo 'run the formatter'; exit 1; }")
    monkeypatch.setenv("FAKE_CLAUDE_WRITE", "a.txt=1")
    office = make_office(tmp_path)
    office.set_autopilot(True, max_rounds=1)
    office.start_task("first")
    office.add_to_queue("second")  # so the first one is accepted by the autopilot
    office.wait_idle(20)

    assert any("run the formatter" in call["prompt"] for call in fake_claude())
    assert office.autopilot["halted"] == "limit" and office.task == "first"  # and it never goes round forever


def test_a_hook_that_tidies_up_is_asked_again(fake_claude, ws, tmp_path):  # noqa: F811
    hook(ws, "pre-commit", "grep -q tidy a.txt || { echo tidy >> a.txt; exit 1; }")
    office = make_office(tmp_path)
    do(office, "write a.txt: 1")

    office.accept()

    assert git(ws, "show", "HEAD:a.txt") == "1\ntidy" and office.history


def test_a_hook_that_asks_something_does_not_wait_for_an_answer(ws):
    hook(ws, "pre-commit", "read answer; [ \"$answer\" = y ]")
    script = "from pathlib import Path; from reviewer.context import run_git; run_git(Path('.'), 'commit', '-m', 'x', '--allow-empty')"
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).parent.parent)}

    done = subprocess.run([sys.executable, "-c", script], cwd=ws, input="y\n", capture_output=True, text=True, env=env)

    assert "ContextError: git commit" in done.stderr


def test_a_key_that_does_not_sign_keeps_no_task_from_starting(fake_claude, ws, tmp_path):  # noqa: F811
    git(ws, "config", "commit.gpgsign", "true")
    git(ws, "config", "gpg.format", "openpgp")
    git(ws, "config", "gpg.program", "false")
    office = make_office(tmp_path)

    do(office, "write a.txt: 1")

    assert office.task and [change["path"] for change in office.changes()["files"]] == ["a.txt", "app.py"]


@pytest.mark.parametrize("kind", ["worktree", "submodule"])
def test_the_offices_own_files_stay_out_of_commits(fake_claude, ws, tmp_path, kind):  # noqa: F811
    side = tmp_path / "side"
    if kind == "worktree":
        git(ws, "worktree", "add", "-q", str(side))
    else:
        outer = tmp_path / "outer"
        outer.mkdir()
        git(outer, "init", "-q")
        git(outer, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(ws), "side")
        side = outer / "side"
    office = Office(side)
    do(office, "write a.txt: 1")
    office.accept()

    assert committed(side) == ["a.txt", "app.py"]


def test_secrets_and_leftovers_are_never_committed(fake_claude, ws, tmp_path):  # noqa: F811
    office = make_office(tmp_path)
    do(office, "write a.txt: 1")
    for name in (".env", ".env.local", ".env.production.local", "nul", ".env.example"):
        (ws / name).write_text("KEY=1\n")

    assert [change["path"] for change in office.changes()["files"]] == [".env.example", "a.txt", "app.py"]
    office.accept()

    assert committed(ws) == [".env.example", "a.txt", "app.py"]
    office.undo(office.history[-1]["commit"])
    assert (ws / ".env").read_text() == "KEY=1\n"


@pytest.mark.parametrize("empty", [True, False])
def test_a_repository_inside_the_project_is_left_alone(fake_claude, ws, tmp_path, empty):  # noqa: F811
    """It was there before the task: test_changes.py has the one a task makes."""
    office = make_office(tmp_path)
    inner = ws / "vendor" / "template"
    inner.mkdir(parents=True)
    git(inner, "init", "-q")
    (inner / "x.js").write_text("1\n")
    if not empty:
        git(inner, "add", "-A")
        git(inner, "commit", "-qm", "theirs")

    do(office, "write a.txt: 1")
    said = [entry["text"] for entry in office._log if "vendor/template/" in entry["text"]]
    assert len(said) == 1 and ".git" in said[0]
    assert [change["path"] for change in office.changes()["files"]] == ["a.txt", "app.py"]
    assert "a git repository of its own" in collect_diff(ws, base=office.baseline).diff

    office.throw_away()
    assert (inner / "x.js").exists() and not (ws / "a.txt").exists()
    office.bring_back()
    office.accept()
    assert committed(ws) == ["a.txt", "app.py"]
    office.undo(office.history[-1]["commit"])
    assert (inner / "x.js").exists() and not (ws / "a.txt").exists()

    do(office, "write b.txt: 1")
    assert "vendor/template/" in fake_claude()[-1]["prompt"]  # the developer heard it, once
    assert len([entry for entry in office._log if "vendor/template/" in entry["text"]]) == 1


def test_checkren_gets_a_plain_diff_whatever_the_user_shows_diffs_with(fake_claude, ws, tmp_path):  # noqa: F811
    git(ws, "config", "diff.external", "echo PRETTY")
    git(ws, "config", "color.ui", "always")
    office = make_office(tmp_path)
    do(office, "write a.txt: 1")
    (ws / "app.py").write_text("print(3)\n")

    diff = collect_diff(ws, base=office.baseline).diff

    assert "\n-print(1)\n+print(3)\n" in diff and "PRETTY" not in diff


def test_a_project_folder_that_is_gone_is_not_made_again(fake_claude, ws, tmp_path, capsys):  # noqa: F811
    office = make_office(tmp_path)
    do(office, "write a.txt: 1")
    for file in ws.rglob("*"):
        file.chmod(0o777)  # git makes its files read-only, and Windows keeps those
    shutil.rmtree(ws)

    for action in (office.accept, office.throw_away, office.request_review, lambda: office.start_task("more")):
        with pytest.raises(Busy, match=re.escape(str(ws))):
            action()
    with pytest.raises(ContextError, match="Папки проекта больше нет"):
        office.changes()
    office.set_autopilot(True, 5)  # goes in the log and in the project's state, which have no place now
    json.dumps(office.snapshot())
    office.close()

    assert not ws.exists()


def test_a_folder_of_everything_is_no_project(projects, tmp_path, monkeypatch):  # noqa: F811
    downloads = tmp_path / "Downloads"
    (downloads / "node_modules").mkdir(parents=True)
    for n in range(8):
        (downloads / f"{n}.txt").write_text("x" * 100)
        (downloads / "node_modules" / f"{n}.js").write_text("x" * 100)
    monkeypatch.setattr(projects_module, "MANY_FILES", 8)
    projects.open(downloads)  # a dependency folder does not count
    projects.close()
    shutil.rmtree(downloads / ".git")

    for limit, value in (("MANY_FILES", 7), ("MANY_BYTES", 799)):
        monkeypatch.setattr(projects_module, "MANY_FILES", 8)
        monkeypatch.setattr(projects_module, limit, value)
        with pytest.raises(ValueError, match="far more than one project"):
            projects.open(downloads)
        assert not (downloads / ".git").exists()

    git(downloads, "init", "-q")  # the user says it is one
    projects.open(downloads)
    assert projects.office is not None
