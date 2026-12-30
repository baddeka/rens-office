"""What the agents changed: showing it, throwing it away, and bringing it back."""

import json

import pytest

from office.agents import Office
from office.changes import MAX_FILE_LINES
from office.core import Busy
from reviewer.context import ContextError

from .conftest import git
from .test_office import fake_claude, request, server  # noqa: F401 (fixtures)

BINARY = b"\x89PNG\0\1\2"


@pytest.fixture
def ws(tmp_path):
    """A project with a file of its own, before the office first opens it."""
    folder = tmp_path / "ws"
    folder.mkdir()
    (folder / "readme.txt").write_text("one\ntwo\nthree\n")
    (folder / "old.py").write_text("print('old')\n")
    return folder


def build(office, task="hello app"):
    office.start_task(task)
    office.wait_idle()


def files(office):
    return {f["path"]: f for f in office.changes()["files"]}


def content(folder):
    return {
        p.relative_to(folder).as_posix(): p.read_bytes()
        for p in folder.rglob("*")
        if p.is_file() and p.relative_to(folder).parts[0] not in (".git", ".rens-office")
    }


# ---------- what changed ----------


def test_shows_every_kind_of_change_with_its_lines(fake_claude, ws):
    (ws / "moved.txt").write_text("a long enough text\nto be told apart\nfrom any other\n")
    office = Office(ws)
    build(office)
    (ws / "readme.txt").write_text("one\n2\nthree\nfour\n")
    (ws / "old.py").unlink()
    (ws / "moved.txt").rename(ws / "файл с пробелом.txt")
    (ws / "logo.png").write_bytes(BINARY)
    (ws / "empty.txt").write_text("")

    found = files(office)

    assert {path: f["status"] for path, f in found.items()} == {
        "app.py": "added", "empty.txt": "added", "logo.png": "added", "old.py": "deleted",
        "readme.txt": "changed", "файл с пробелом.txt": "renamed",
    }
    assert found["readme.txt"]["lines"] == [
        ["@", 1, 1, ""], [" ", 1, 1, "one"], ["-", 2, None, "two"], ["+", None, 2, "2"], [" ", 3, 3, "three"], ["+", None, 4, "four"],
    ]
    assert (found["readme.txt"]["added"], found["readme.txt"]["removed"]) == (2, 1)
    assert found["logo.png"]["binary"] and not found["logo.png"]["lines"]
    assert found["файл с пробелом.txt"]["from"] == "moved.txt"


def test_lines_that_look_like_a_patch_are_only_content(fake_claude, ws):
    office = Office(ws)
    build(office)
    tricky = ["diff --git a/x b/x", "@@ -1 +1 @@", "--- a/x", "+++ b/x", "Binary files a and b differ"]
    (ws / "tricky.txt").write_text("\n".join(tricky) + "\n")

    found = files(office)

    assert set(found) == {"app.py", "tricky.txt"}
    assert [line[3] for line in found["tricky.txt"]["lines"][1:]] == tricky
    assert found["tricky.txt"]["added"] == len(tricky)


def test_a_file_turned_into_a_link_keeps_the_others_in_step(fake_claude, ws):
    office = Office(ws)
    build(office)
    (ws / "old.py").unlink()
    (ws / "old.py").symlink_to("readme.txt")
    (ws / "readme.txt").write_text("one\ntwo\nthree\nfour\n")

    found = files(office)

    assert (found["old.py"]["added"], found["old.py"]["removed"]) == (1, 1)
    assert found["readme.txt"]["lines"][-1] == ["+", None, 4, "four"]


def test_a_huge_file_is_cut_and_says_so(fake_claude, ws):
    office = Office(ws)
    build(office)
    (ws / "data.txt").write_text("x\n" * 5000)

    found = files(office)["data.txt"]

    assert found["added"] == 5000
    assert len(found["lines"]) == MAX_FILE_LINES
    assert found["more"] == 5001 - MAX_FILE_LINES


def test_edits_made_before_the_task_are_not_the_agents(fake_claude, ws):
    office = Office(ws)
    build(office)
    office.accept()
    (ws / "readme.txt").write_text("my own edit\n")
    build(office, "second")
    (ws / "second.py").write_text("print(2)\n")

    assert set(files(office)) == {"second.py"}
    office.throw_away()
    office.wait_idle()

    assert (ws / "readme.txt").read_text() == "my own edit\n"
    assert (ws / "app.py").exists()  # accepted before, so it stays
    assert not (ws / "second.py").exists()


def test_looking_leaves_what_the_user_staged_alone(fake_claude, ws):
    office = Office(ws)
    build(office)
    office._git("add", "app.py")
    before = office._git("status", "--porcelain")

    office.changes()

    assert office._git("status", "--porcelain") == before


# ---------- throwing away ----------


def test_throwing_away_puts_every_file_back(fake_claude, ws):
    office = Office(ws)
    before = content(ws)
    build(office)
    (ws / "readme.txt").write_text("changed\n")
    (ws / "old.py").unlink()
    (ws / "new" / "deep").mkdir(parents=True)
    (ws / "new" / "deep" / "a.txt").write_text("a")

    office.throw_away()
    office.wait_idle()

    assert content(ws) == before
    assert not (ws / "new").exists()
    assert office._git("status", "--porcelain") == ""
    state = office.snapshot()
    assert state["task"] is None and state["verdict"] is None
    assert state["thrown"]["title"] == "hello app"
    with pytest.raises(ValueError):
        office.throw_away()


def test_bringing_back_restores_the_work_and_its_review(fake_claude, ws, monkeypatch):
    office = Office(ws)
    build(office)
    office.request_review()
    office.wait_idle()
    after, verdict = content(ws), office.verdict

    office.throw_away()
    office.wait_idle()
    # The office may be closed in between.
    office = Office(ws)
    assert office.snapshot()["thrown"]
    office.bring_back()
    office.wait_idle()

    assert content(ws) == after
    assert (office.task, office.task_title, office.verdict) == ("hello app", "hello app", verdict)
    assert office.snapshot()["thrown"] is None
    assert set(files(office)) == {"app.py"}
    office.accept()
    assert "app.py" in office._git("show", "--name-only", "--format=", "HEAD")


def test_commits_made_during_the_task_are_undone_without_rewriting_history(fake_claude, ws):
    office = Office(ws)
    before = content(ws)
    build(office)
    office._git("add", "-A")
    office._git(*office._identity(), "commit", "-q", "-m", "the developer committed")
    committed = office._git("rev-parse", "HEAD")

    office.throw_away()
    office.wait_idle()

    assert content(ws) == before
    assert office._git("status", "--porcelain") == ""
    assert office._git("merge-base", committed, "HEAD") == committed
    build(office, "next")
    assert set(files(office)) == {"app.py"}

    office.throw_away()
    office.bring_back()
    office.wait_idle()
    assert set(files(office)) == {"app.py"}


def test_what_a_thrown_away_gitignore_hid_is_set_aside_and_comes_back(fake_claude, ws):
    office = Office(ws)
    build(office)
    (ws / ".gitignore").write_text("dist/\nlocal.db\n")
    (ws / "dist").mkdir()
    (ws / "dist" / "bundle.js").write_text("built")
    (ws / "local.db").write_text("rows")
    after = content(ws)

    office.throw_away()
    office.wait_idle()

    assert set(content(ws)) == {"readme.txt", "old.py"}
    assert (ws / ".rens-office" / "thrown" / "local.db").read_text() == "rows"
    assert "local.db" in office._log[-1]["text"]
    assert office._git("status", "--porcelain") == ""

    office.bring_back()
    office.wait_idle()
    assert content(ws) == after
    assert "rows" not in json.dumps(office.changes())


def test_a_folder_set_aside_whole_is_merged_back(fake_claude, ws):
    office = Office(ws)
    build(office)
    (ws / "web" / "dist").mkdir(parents=True)
    (ws / "web" / ".gitignore").write_text("dist/\n")
    (ws / "web" / "index.html").write_text("<p>hi")
    (ws / "web" / "dist" / "out.js").write_text("built")
    after = content(ws)

    office.throw_away()
    assert not (ws / "web").exists()
    office.bring_back()
    office.wait_idle()

    assert content(ws) == after


def test_a_repository_made_inside_the_project_survives(fake_claude, ws):
    office = Office(ws)
    build(office)
    inner = ws / "site"
    inner.mkdir()
    (inner / "index.html").write_text("<p>hi")
    git(inner, "init", "-q")
    git(inner, "add", "-A")
    git(inner, "config", "maintenance.auto", "false")  # git tidies up after a commit, and its lock would come and go
    git(inner, "-c", "user.name=T", "-c", "user.email=t@example.com", "commit", "-q", "-m", "scaffold")
    after = content(ws)

    office.throw_away()
    assert not inner.exists()
    office.bring_back()
    office.wait_idle()

    assert content(ws) == after
    git(inner, "log", "-1")


def test_a_failure_halfway_leaves_all_of_the_work(fake_claude, ws, monkeypatch):
    office = Office(ws)
    build(office)
    (ws / "readme.txt").write_text("changed\n")
    after, real, calls = content(ws), office._git, []

    def failing(*args, **kwargs):
        if args[0] == "read-tree" and not calls:
            calls.append(args)
            (ws / "readme.txt").unlink()  # git got this far before a file would not budge
            raise ContextError("unable to write a file")
        return real(*args, **kwargs)

    monkeypatch.setattr(office, "_git", failing)
    with pytest.raises(ContextError):
        office.throw_away()

    assert content(ws) == after
    assert office.task == "hello app" and office.thrown is None
    office.throw_away()  # and the next try works
    office.wait_idle()
    assert not (ws / "app.py").exists()


def test_nothing_moves_while_another_git_command_runs(fake_claude, ws):
    office = Office(ws)
    build(office)
    after = content(ws)
    lock = ws / ".git" / "index.lock"
    lock.write_text("")

    assert set(files(office)) == {"app.py"}  # looking needs no lock
    with pytest.raises(ContextError):
        office.throw_away()

    lock.unlink()
    assert content(ws) == after and office.task == "hello app"


def test_files_the_project_already_ignored_stay(fake_claude, ws):
    (ws / ".gitignore").write_text(".env\n")
    (ws / ".env").write_text("KEY=mine")
    office = Office(ws)
    build(office)

    office.throw_away()
    office.wait_idle()

    assert (ws / ".env").read_text() == "KEY=mine"


def test_bringing_back_never_mixes_with_newer_edits(fake_claude, ws):
    office = Office(ws)
    build(office)
    office.throw_away()
    (ws / "readme.txt").write_text("edited since\n")

    with pytest.raises(ValueError, match="refs/rens-office/thrown/"):
        office.bring_back()

    assert (ws / "readme.txt").read_text() == "edited since\n"
    assert not (ws / "app.py").exists()


def test_the_next_task_ends_the_chance_to_bring_back(fake_claude, ws):
    office = Office(ws)
    build(office)
    office.throw_away()
    build(office, "another")

    assert office.snapshot()["thrown"] is None
    with pytest.raises(ValueError):
        office.bring_back()


def test_the_developer_hears_that_its_work_is_gone_once(fake_claude, ws):
    office = Office(ws)
    build(office)
    office.throw_away()
    build(office, "another")
    build(office, "and more")

    prompts = [call["prompt"] for call in fake_claude()]
    assert ["threw away" in prompt for prompt in prompts] == [False, True, False]
    assert "hello app" in prompts[1]


def test_a_thrown_away_idea_can_be_given_again(fake_claude, ws):
    office = Office(ws)
    office.generate_ideas("anything")
    office.wait_idle()
    best = next(n for n, idea in enumerate(office.ideas) if idea["recommended"])
    office.hand_off(best)
    office.wait_idle()

    office.throw_away()
    assert not office.ideas[best]["handed"]
    office.set_autopilot(True)  # never by itself: the user has just said no to it
    office.wait_idle()
    assert office.task is None and not office.ideas[best]["handed"]

    office.set_autopilot(False)
    office.bring_back()
    office.wait_idle()
    assert office.ideas[best]["handed"]


def test_nothing_is_thrown_away_while_someone_works(fake_claude, ws):
    office = Office(ws)
    build(office)
    office.agents["reviewer"]["status"] = "reviewing"

    with pytest.raises(Busy):
        office.throw_away()
    assert (ws / "app.py").exists()


def test_the_chosen_style_follows_the_design_file(fake_claude, ws):
    office = Office(ws)
    office.propose_styles("a timer")
    office.wait_idle()
    office.choose_style(0)
    build(office)
    office.choose_style(1)

    office.throw_away()
    assert office.styles["chosen"] == 0  # picked before the task, so DESIGN.md still has it
    office.bring_back()
    office.wait_idle()
    assert office.styles["chosen"] == 1


def test_work_begun_before_the_office_kept_a_start_can_be_thrown_away(fake_claude, ws):
    office = Office(ws)
    before = content(ws)
    build(office)
    office.start = None  # as loaded from an older version's state

    assert set(files(office)) == {"app.py"}
    office.throw_away()
    assert content(ws) == before
    office.bring_back()
    office.wait_idle()
    assert (ws / "app.py").exists()


def test_a_damaged_record_of_thrown_work_is_forgotten(fake_claude, ws):
    office = Office(ws)
    build(office)
    office.throw_away()
    office.wait_idle()
    path = ws / ".rens-office" / "state.json"
    saved = json.loads(path.read_text(encoding="utf-8"))
    for broken in ({"aside": ["../../outside"]}, {"commit": "f" * 40}, {"owner": "nobody"}, {"task": None}):
        path.write_text(json.dumps({**saved, "thrown": {**saved["thrown"], **broken}}), encoding="utf-8")
        assert Office(ws).thrown is None


# ---------- over HTTP ----------


def test_the_page_shows_throws_away_and_brings_back(fake_claude, server):
    base, office = server
    json_type = {"Content-Type": "application/json"}

    status, answer = request(base + "/api/changes")
    assert status == 400 and json.loads(answer)["error"]

    build(office)
    status, answer = request(base + "/api/changes")
    assert status == 200 and [f["path"] for f in json.loads(answer)["files"]] == ["app.py"]
    assert request(base + "/api/changes", headers={"Host": "evil.example"})[0] == 403

    status, answer = request(base + "/api/throw-away", "POST", {}, json_type)
    state = json.loads(answer)
    assert status == 200 and state["task"] is None and state["thrown"]["title"] == "hello app"
    office.wait_idle()
    status, answer = request(base + "/api/bring-back", "POST", {}, json_type)
    state = json.loads(answer)
    assert status == 200 and state["task"] == "hello app" and state["thrown"] is None
    office.wait_idle()
