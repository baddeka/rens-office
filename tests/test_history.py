"""The accepted tasks: what each one changed, undoing one, and bringing it back."""

import json
import subprocess

import pytest

from office.agents import Office
from office.core import Busy
from office.memory import STATE_FILE
from reviewer.context import ContextError

from .conftest import git, wait_for_file
from .test_changes import content
from .test_office import fake_claude, request, server  # noqa: F401 (fixtures)
from .test_queue import post


@pytest.fixture
def ws(tmp_path):
    """A project with files of its own, before the office first opens it."""
    folder = tmp_path / "ws"
    folder.mkdir()
    (folder / "app.py").write_text("print('hello')\n")
    (folder / "list.txt").write_text("".join(f"line {n}\n" for n in range(1, 21)))
    return folder


def build(office, *tasks):
    for task in tasks:
        office.start_task(task)
        office.wait_idle()
        office.accept()


def out(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True).stdout.strip()


def edit_line(ws, number, text):
    lines = (ws / "list.txt").read_text().splitlines()
    lines[number - 1] = text
    (ws / "list.txt").write_text("\n".join(lines) + "\n")


def clean(ws):
    """Nothing half-done is left behind: no changed files, no copy of the project."""
    return out(ws, "status", "--porcelain") == "" and len(out(ws, "worktree", "list").splitlines()) == 1


# ---------- undo ----------


def test_undo_takes_out_one_task_and_leaves_the_others(fake_claude, ws):
    office = Office(ws)
    build(office, "write a.txt: a", "write b.txt: b", "write c.txt: c")
    commits = [done["commit"] for done in office.history]

    office.undo(commits[1])
    office.wait_idle()

    assert set(content(ws)) == {"app.py", "list.txt", "a.txt", "c.txt"}
    assert clean(ws)
    assert out(ws, "log", "-1", "--format=%s") == "office: undone: write b.txt: b"
    assert office.baseline == office.history[1]["undone"] == out(ws, "rev-parse", "HEAD")
    assert commits[2] in out(ws, "log", "--format=%H").splitlines()  # history only grows
    with pytest.raises(ValueError, match="already"):
        office.undo(commits[1])


def test_redo_puts_it_back(fake_claude, ws):
    office = Office(ws)
    build(office, "write a.txt: a", "write b.txt: b")
    before = content(ws)
    first = office.history[0]["commit"]
    office.undo(first)
    office.wait_idle()

    office.redo(first)
    office.wait_idle()

    assert content(ws) == before and clean(ws)
    assert "undone" not in office.history[0]
    with pytest.raises(ValueError, match="not undone"):
        office.redo(first)
    office.undo(first)  # and round again
    assert "a.txt" not in content(ws)


def test_undo_of_an_edit_keeps_later_edits_of_the_same_file(fake_claude, ws):
    office = Office(ws)
    for number, text in ((2, "TWO"), (18, "EIGHTEEN")):
        office.start_task(f"change line {number}")
        office.wait_idle()
        edit_line(ws, number, text)
        office.accept()

    office.undo(office.history[0]["commit"])

    lines = (ws / "list.txt").read_text().splitlines()
    assert (lines[1], lines[17]) == ("line 2", "EIGHTEEN")


def add_function(office, ws, name):
    """A task done the way tasks usually are: its function goes below the ones before."""
    office.start_task(f"add {name}")
    office.wait_idle()
    with (ws / "shop.py").open("a") as f:
        f.write(function(name))
    office.accept()


def function(name):
    return f"\n\ndef {name}():\n    return '{name}'\n"


@pytest.mark.parametrize("order", [(0, 1, 2), (2, 1, 0), (1, 0, 2), (0, 2, 1)])
def test_tasks_that_added_below_each_other_come_out_and_go_back_in_any_order(fake_claude, ws, order):
    (ws / "shop.py").write_text("PRICES = {}\n")
    office = Office(ws)
    names = ["add", "total", "report"]
    for name in names:
        add_function(office, ws, name)
    commits, there, first = [done["commit"] for done in office.history], set(names), "PRICES = {}\n"

    for n in order:
        office.undo(commits[n])
        there.remove(names[n])
        assert (ws / "shop.py").read_text() == first + "".join(map(function, filter(there.__contains__, names)))
    for n in order:
        office.redo(commits[n])
        there.add(names[n])
        text = (ws / "shop.py").read_text()
        assert text.startswith(first) and all(text.count(function(name)) == (name in there) for name in names)
    assert clean(ws)


def test_the_user_hears_where_later_work_stands_next_to_an_undone_task(fake_claude, ws):
    (ws / "shop.py").write_text("PRICES = {}\n")
    office = Office(ws)
    add_function(office, ws, "add")
    build(office, "write a.txt: a")
    add_function(office, ws, "total")

    office.undo(office.history[1]["commit"])
    assert "shop.py" not in office._log[-1]["text"]
    office.undo(office.history[0]["commit"])
    assert office._log[-1]["text"].endswith("right next to it in shop.py, so check that everything still works.")
    office.redo(office.history[0]["commit"])  # just as it was, so there is nothing to look out for
    assert office._log[-1]["text"] == "Brought back into the project: “add add”."


def test_when_later_work_changed_the_same_lines_nothing_moves(fake_claude, ws):
    office = Office(ws)
    for text in ("first", "second"):
        office.start_task(text)
        office.wait_idle()
        edit_line(ws, 5, text)
        office.accept()
    before, head = content(ws), out(ws, "rev-parse", "HEAD")

    with pytest.raises(ValueError, match="same lines"):
        office.undo(office.history[0]["commit"])

    assert content(ws) == before and out(ws, "rev-parse", "HEAD") == head and clean(ws)
    assert "undone" not in office.history[0]
    office.undo(office.history[1]["commit"])  # the later one first, as the message says
    office.undo(office.history[0]["commit"])
    assert "line 5\n" in (ws / "list.txt").read_text()


def test_bringing_back_over_later_work_says_so_in_its_own_words(fake_claude, ws):
    office = Office(ws)
    office.start_task("first")
    office.wait_idle()
    edit_line(ws, 5, "first")
    office.accept()
    office.undo(office.history[0]["commit"])
    office.start_task("second")
    office.wait_idle()
    edit_line(ws, 5, "second")
    office.accept()

    with pytest.raises(ValueError, match="can't be brought back"):
        office.redo(office.history[0]["commit"])
    assert "second\n" in (ws / "list.txt").read_text() and office.history[0]["undone"]


def test_edits_by_hand_are_kept_and_not_mixed_in(fake_claude, ws):
    office = Office(ws)
    build(office, "write a.txt: a")
    edit_line(ws, 9, "by hand")
    (ws / "own.txt").write_text("mine\n")

    office.undo(office.history[0]["commit"])

    assert "by hand\n" in (ws / "list.txt").read_text() and (ws / "own.txt").exists() and not (ws / "a.txt").exists()
    subjects = out(ws, "log", "-2", "--format=%s").splitlines()
    assert subjects == ["office: undone: write a.txt: a", "office: before undo"]


def test_edits_made_before_the_task_are_not_undone_with_it(fake_claude, ws):
    office = Office(ws)
    build(office, "write a.txt: a")
    edit_line(ws, 9, "by hand")  # not committed: accepting the next task commits it along
    build(office, "write b.txt: b")

    office.undo(office.history[1]["commit"])

    assert "by hand\n" in (ws / "list.txt").read_text() and not (ws / "b.txt").exists()
    assert [f["path"] for f in office.accepted_changes(office.history[1]["commit"])["files"]] == ["b.txt"]


def test_commits_made_during_the_task_are_undone_too(fake_claude, ws):
    office = Office(ws)
    build(office, "write a.txt: a")
    office.start_task("write b.txt: b")
    office.wait_idle()
    git(ws, "add", "-A")
    git(ws, "-c", "user.name=x", "-c", "user.email=x@example.com", "commit", "-qm", "by the agent")
    (ws / "more.txt").write_text("more\n")
    office.accept()

    office.undo(office.history[1]["commit"])

    assert set(content(ws)) == {"app.py", "list.txt", "a.txt"}


def test_undo_waits_until_the_open_task_is_settled(fake_claude, ws, tmp_path, monkeypatch):
    office = Office(ws)
    build(office, "write a.txt: a")
    pid_file = tmp_path / "child.pid"
    monkeypatch.setenv("FAKE_CLAUDE_HANG", str(pid_file))
    office.start_task("write b.txt: b")
    wait_for_file(pid_file)
    with pytest.raises(Busy):
        office.undo(office.history[0]["commit"])
    office.stop("backend")
    office.wait_idle()
    with pytest.raises(ValueError, match="Accept the work"):
        office.undo(office.history[0]["commit"])
    office.throw_away()
    office.undo(office.history[0]["commit"])
    assert not (ws / "a.txt").exists()


def test_the_next_task_is_judged_against_the_files_after_the_undo(fake_claude, ws):
    office = Office(ws)
    build(office, "write a.txt: a", "write b.txt: b")
    office.undo(office.history[0]["commit"])
    office.start_task("write c.txt: c")
    office.wait_idle()

    office.request_review()
    office.wait_idle()

    prompt = fake_claude()[-1]["prompt"]
    assert "c.txt" in prompt and "b/a.txt" not in prompt
    assert [f["path"] for f in office.changes()["files"]] == ["c.txt"]


def test_the_agents_hear_about_it_once(fake_claude, ws):
    office = Office(ws)
    build(office, "write a.txt: a", "write b.txt: b")
    a, b = (done["commit"] for done in office.history)
    office.undo(a)
    office.undo(b)
    office.redo(b)  # before anyone heard, so there is nothing to tell

    office.start_task("write c.txt: c")
    office.wait_idle()
    told = fake_claude()[-1]["prompt"]
    assert "undid the accepted work on “write a.txt: a”" in told and "“write b.txt: b”" not in told
    office.accept()

    office.redo(a)  # they heard it was gone, so they hear it is back
    office.start_task("write d.txt: d")
    office.wait_idle()
    told = fake_claude()[-1]["prompt"]
    assert "brought the work on “write a.txt: a” back" in told and "undid" not in told


def test_undone_work_is_left_out_of_what_a_new_conversation_hears(fake_claude, ws):
    office = Office(ws)
    build(office, "write a.txt: a", "write b.txt: b")
    office.undo(office.history[0]["commit"])
    office.wait_idle()
    office.close()

    again = Office(ws)
    assert again.history[0]["undone"] and "undone" not in again.history[1]
    again.start_task("write c.txt: c")
    again.wait_idle()

    prompt = fake_claude()[-1]["prompt"]
    assert "- write b.txt: b" in prompt and "- write a.txt: a" not in prompt
    again.accept()
    again.redo(again.history[0]["commit"])
    assert (ws / "a.txt").exists()


def test_the_work_survives_a_squashed_history(fake_claude, ws):
    office = Office(ws)
    build(office, "write a.txt: a", "write b.txt: b")
    first = out(ws, "rev-list", "--max-parents=0", "HEAD")
    git(ws, "reset", "-q", "--soft", first)
    git(ws, "-c", "user.name=x", "-c", "user.email=x@example.com", "commit", "-qm", "squashed")
    git(ws, "reflog", "expire", "--expire=now", "--all")
    git(ws, "gc", "-q", "--prune=now")
    office.close()

    again = Office(ws)
    again.undo(again.history[0]["commit"])

    assert not (ws / "a.txt").exists() and (ws / "b.txt").exists()


def test_a_task_accepted_before_the_office_kept_its_work_can_be_undone(fake_claude, ws):
    office = Office(ws)
    build(office, "write a.txt: a", "write b.txt: b")
    for done in office.history:
        del done["work"]  # as an older version saved it

    assert [f["path"] for f in office.accepted_changes(office.history[1]["commit"])["files"]] == ["b.txt"]
    office.undo(office.history[1]["commit"])
    assert not (ws / "b.txt").exists() and (ws / "a.txt").exists()


def test_work_git_no_longer_has_says_so(fake_claude, ws):
    office = Office(ws)
    build(office, "write a.txt: a")
    office.history[0].update(commit="0" * 40, work="1" * 40)

    with pytest.raises(ValueError, match="no longer has"):
        office.undo("0" * 40)
    with pytest.raises(ValueError, match="no such task"):
        office.undo("nope")


def test_a_task_that_changed_nothing_has_nothing_to_undo(fake_claude, ws):
    office = Office(ws)
    build(office, "only look", "only look again")

    with pytest.raises(ValueError, match="changed no files"):
        office.undo(office.history[1]["commit"])
    assert clean(ws)


@pytest.mark.parametrize("action", ["undo", "redo"])
def test_cut_short_before_it_could_write_it_down(fake_claude, ws, action):
    """The office is killed right after the files changed: the list says one thing, the files another."""
    office = Office(ws)
    build(office, "write a.txt: a", "write b.txt: b")
    commit = office.history[0]["commit"]
    if action == "redo":
        office.undo(commit)
    saved = (ws / STATE_FILE).read_text()
    getattr(office, action)(commit)
    office.close()
    (ws / STATE_FILE).write_text(saved)

    again = Office(ws)
    assert (ws / "a.txt").exists() == bool(again.history[0].get("undone"))  # out of step
    getattr(again, action)(commit)  # what the user meant is done, and the list says so

    assert (ws / "a.txt").exists() != bool(again.history[0].get("undone"))
    for step in ("undo", "redo", "undo") if action == "redo" else ("redo", "undo", "redo"):
        getattr(again, step)(commit)
        assert (ws / "a.txt").exists() == (step == "redo") and (ws / "b.txt").exists()
    assert clean(ws)


def test_a_task_that_later_work_took_out_can_be_undone_and_brought_back(fake_claude, ws):
    office = Office(ws)
    build(office, "write a.txt: a")
    (ws / "a.txt").unlink()  # by hand

    office.undo(office.history[0]["commit"])
    assert office.history[0]["undone"] and not (ws / "a.txt").exists()
    git(ws, "gc", "-q", "--prune=now")
    office.redo(office.history[0]["commit"])

    assert (ws / "a.txt").read_text() == "a\n" and "undone" not in office.history[0]


def test_the_projects_hooks_stay_out_of_it(fake_claude, ws):
    office = Office(ws)
    build(office, "write a.txt: a")
    for name in ("post-checkout", "pre-commit", "prepare-commit-msg"):
        hook = ws / ".git" / "hooks" / name
        hook.parent.mkdir(exist_ok=True)
        hook.write_text(f"#!/bin/sh\necho ran >>'{ws.parent}/hooks-ran'\nexit 1\n", encoding="utf-8")
        hook.chmod(0o755)

    office.undo(office.history[0]["commit"])

    assert not (ws / "a.txt").exists() and not (ws.parent / "hooks-ran").exists()


def test_undo_without_a_git_name(fake_claude, ws, monkeypatch, tmp_path):
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "none"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for name in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL", "EMAIL"):
        monkeypatch.delenv(name, raising=False)
    office = Office(ws)
    build(office, "write a.txt: a", "write b.txt: b")

    office.undo(office.history[0]["commit"])

    assert out(ws, "log", "-1", "--format=%an") == "Rens Office" and not (ws / "a.txt").exists()


def test_files_that_cannot_be_put_in_place_leave_the_task_as_it_was(fake_claude, ws, monkeypatch):
    office = Office(ws)
    build(office, "write a.txt: a", "write b.txt: b")
    before, head = content(ws), out(ws, "rev-parse", "HEAD")
    put_back = office._put_back

    def locked(commit, set_aside=False):
        put_back(commit, set_aside)
        if commit != "HEAD":
            raise ContextError("unable to unlink old 'b.txt'")

    monkeypatch.setattr(office, "_put_back", locked)
    with pytest.raises(ContextError, match="unlink"):
        office.undo(office.history[1]["commit"])

    assert content(ws) == before and out(ws, "rev-parse", "HEAD") == head and clean(ws)
    assert "undone" not in office.history[1]


def test_names_with_spaces_and_other_letters(fake_claude, ws):
    office = Office(ws)
    office.start_task("файлы")
    office.wait_idle()
    (ws / "папка").mkdir()
    (ws / "папка" / "мой файл.txt").write_text("привет\n", encoding="utf-8")
    (ws / "logo.png").write_bytes(b"\x89PNG\0\1\2")
    office.accept()
    before = content(ws)

    office.undo(office.history[0]["commit"])
    assert not (ws / "папка").exists() and not (ws / "logo.png").exists()
    office.redo(office.history[0]["commit"])
    assert content(ws) == before


# ---------- the list ----------


def test_the_project_list_does_not_count_undone_tasks(fake_claude, tmp_path):
    from office.projects import Projects

    projects = Projects(tmp_path / "projects", lambda folder, lang: Office(folder, lang=lang))
    projects.create("shop")
    build(projects.office, "write a.txt: a", "write b.txt: b")
    projects.office.undo(projects.office.history[1]["commit"])
    projects.office.wait_idle()

    shop = projects.list()[0]
    assert (shop["done"], shop["last_done"]) == (1, "write a.txt: a")


def test_a_broken_entry_does_not_break_the_list(fake_claude, ws):
    office = Office(ws)
    build(office, "write a.txt: a")
    office.close()
    state = ws / STATE_FILE
    saved = json.loads(state.read_text(encoding="utf-8"))
    saved["history"][0].update(work=5, undone=["x"])
    state.write_text(json.dumps(saved), encoding="utf-8")

    again = Office(ws)
    commit = again.history[0]["commit"]
    assert again.accepted_changes(commit)["files"]
    with pytest.raises(ValueError):
        again.redo(commit)


def test_the_history_over_http(fake_claude, server):  # noqa: F811
    url, office = server
    build(office, "write a.txt: a", "write b.txt: b")
    state = json.loads(request(url + "/api/state")[1])
    commit = state["history"][0]["commit"]

    status, answer = request(f"{url}/api/changes?commit={commit}")
    assert status == 200 and {f["path"] for f in json.loads(answer)["files"]} == {"a.txt", "app.py"}
    assert request(f"{url}/api/changes?commit=nope")[0] == 400
    assert request(f"{url}/api/changes?commit=HEAD")[0] == 400  # only what the office accepted
    status, state = post(url, "/api/undo", {"commit": commit})
    assert status == 200 and state["history"][0]["undone"]
    status, state = post(url, "/api/redo", {"commit": commit})
    assert status == 200 and "undone" not in state["history"][0]
    assert post(url, "/api/undo", {})[0] == 400
