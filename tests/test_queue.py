"""The queue: tasks waiting their turn, one commit each, by hand and with the autopilot."""

import json
import subprocess
import time

import pytest

from office.agents import Office
from office.memory import STATE_FILE
from office.task_queue import MAX_QUEUE

from .conftest import wait_for_file
from .test_office import fake_claude, make_office, request, server  # noqa: F401 (fixtures)


def post(url, path, body):
    status, answer = request(url + path, "POST", body, {"Content-Type": "application/json"})
    return status, json.loads(answer)


REJECTED = '{"summary": "no", "issues": [{"severity": "major", "file": "app.py", "line": 1, "title": "Bug", "explanation": "x", "suggestion": "y"}]}'


def notices(office):
    """What the page would ring about, collected as the office sends it."""
    heard = []
    broadcast = office._broadcast

    def listen(event):
        if event["type"] == "notice":
            heard.append((event["kind"], event["agent"], event["text"]))
        broadcast(event)

    office._broadcast = listen
    return heard


def drain(events):
    """Every event the office has sent to a page so far."""
    sent = []
    while not events.empty():
        sent.append(events.get())
    return sent


def changed_in(office, commit):
    out = subprocess.run(
        ["git", "show", "--name-only", "--format=", commit], cwd=office.workspace, capture_output=True, text=True, check=True
    )
    return out.stdout.split()


def titles(office):
    return [item["title"] for item in office.queue]


def test_a_task_starts_at_once_when_nothing_is_ahead(fake_claude, tmp_path):
    office = make_office(tmp_path)

    office.add_to_queue("write a.txt: one", "frontend")
    office.wait_idle()

    assert (office.task, office.owner, office.queue) == ("write a.txt: one", "frontend", [])
    assert (office.workspace / "a.txt").read_text() == "one\n"


def test_each_task_waits_for_accept_and_gets_a_commit_of_its_own(fake_claude, tmp_path):
    office = make_office(tmp_path)
    for name in "abc":
        office.add_to_queue(f"write {name}.txt: {name}")
    office.wait_idle()
    assert titles(office) == ["write b.txt: b", "write c.txt: c"]
    assert not (office.workspace / "b.txt").exists()

    for _ in "abc":
        office.accept()
        office.wait_idle()

    assert office.queue == [] and office.task is None
    assert [done["title"] for done in office.history] == ["write a.txt: a", "write b.txt: b", "write c.txt: c"]
    assert [changed_in(office, done["commit"]) for done in office.history] == [["a.txt", "app.py"], ["b.txt"], ["c.txt"]]


def test_the_autopilot_works_through_the_queue_and_leaves_the_last_to_the_user(fake_claude, tmp_path):
    office = make_office(tmp_path)
    heard = notices(office)
    office.set_autopilot(True)
    for name in "abc":
        office.add_to_queue(f"write {name}.txt: {name}")
    office.wait_idle(60)

    assert [done["title"] for done in office.history] == ["write a.txt: a", "write b.txt: b"]
    assert office.task == "write c.txt: c" and office.verdict["approved"]
    assert office.autopilot["halted"] == "approved" and office.queue == []
    # The user is called once, when there is something for them to do.
    assert [(kind, agent) for kind, agent, _ in heard] == [("done", "reviewer")]
    assert "write c.txt: c" in heard[0][2]


def test_a_task_queued_behind_approved_work_moves_it_on(fake_claude, tmp_path):
    office = make_office(tmp_path)
    office.set_autopilot(True)
    office.start_task("write a.txt: a")
    office.wait_idle(30)
    assert office.autopilot["halted"] == "approved" and office.history == []

    office.add_to_queue("write b.txt: b")
    office.wait_idle(30)

    assert [done["title"] for done in office.history] == ["write a.txt: a"]
    assert office.task == "write b.txt: b" and office.verdict["approved"]


def test_without_the_autopilot_approved_work_waits_for_accept(fake_claude, tmp_path):
    office = make_office(tmp_path)
    office.add_to_queue("write a.txt: a")
    office.add_to_queue("write b.txt: b")
    office.wait_idle()
    office.request_review()
    office.wait_idle()

    assert office.verdict["approved"] and office.history == []
    assert titles(office) == ["write b.txt: b"]


def test_the_queue_waits_when_the_reviewer_is_never_satisfied(fake_claude, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE_REVIEW", REJECTED)
    office = make_office(tmp_path)
    heard = notices(office)
    office.set_autopilot(True, 1)
    office.add_to_queue("write a.txt: a")
    office.add_to_queue("write b.txt: b")
    office.wait_idle(30)

    assert office.autopilot["halted"] == "limit" and titles(office) == ["write b.txt: b"]
    assert office.history == [] and [kind for kind, *_ in heard] == ["problem"]


def test_a_task_that_fails_stops_the_queue_until_the_user_decides(fake_claude, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE_FAIL", "1")
    office = make_office(tmp_path)
    heard = notices(office)
    office.set_autopilot(True)
    office.add_to_queue("write a.txt: a")
    office.add_to_queue("write b.txt: b")
    office.wait_idle()
    assert titles(office) == ["write b.txt: b"] and office.autopilot["halted"] == "error"
    assert [(kind, agent) for kind, agent, _ in heard] == [("problem", "backend")]

    monkeypatch.delenv("FAKE_CLAUDE_FAIL")
    office.throw_away()
    office.start_queue()
    office.wait_idle(30)

    assert office.task == "write b.txt: b" and office.verdict["approved"]


def test_a_commit_git_refuses_stops_the_queue_with_the_work_in_place(fake_claude, tmp_path):
    office = make_office(tmp_path)
    heard = notices(office)
    office.start_task("write a.txt: a")
    office.wait_idle()
    hook = office.workspace / ".git" / "hooks" / "pre-commit"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\necho 'the linter says no' >&2\nexit 1\n")
    hook.chmod(0o755)

    office.set_autopilot(True)
    office.add_to_queue("write b.txt: b")
    office.wait_idle(30)

    assert office.task == "write a.txt: a" and office.history == [] and titles(office) == ["write b.txt: b"]
    assert office.autopilot["halted"] == "error"
    assert heard[-1][0] == "problem" and "the linter says no" in heard[-1][2]


def test_stopping_a_developer_keeps_the_rest_waiting(fake_claude, tmp_path, monkeypatch):
    pid_file = tmp_path / "child.pid"
    monkeypatch.setenv("FAKE_CLAUDE_HANG", str(pid_file))
    office = make_office(tmp_path)
    heard = notices(office)
    office.set_autopilot(True)
    office.add_to_queue("write a.txt: a")
    office.add_to_queue("write b.txt: b")
    wait_for_file(pid_file)

    office.stop("backend")
    office.wait_idle()

    assert titles(office) == ["write b.txt: b"] and office.autopilot["halted"] == "stopped"
    assert heard == []  # the user did it, so there is nothing to call them for


def test_a_night_list_waits_for_a_used_up_limit_to_reset(fake_claude, tmp_path, monkeypatch):
    resets = time.mktime((2026, 12, 25, 3, 45, 0, 0, 0, -1))
    monkeypatch.setenv("FAKE_CLAUDE_LIMIT_WAIT", str(int(resets)))
    office = make_office(tmp_path)
    events, _ = office.subscribe()
    office.set_autopilot(True)
    office.add_to_queue("write a.txt: a")
    office.add_to_queue("write b.txt: b")
    office.wait_idle(30)

    assert [done["title"] for done in office.history] == ["write a.txt: a"] and office.autopilot["halted"] == "approved"
    assert all(call["patient"] for call in fake_claude())
    said = [entry["text"] for entry in office._log if "Лимит Claude исчерпан" in entry["text"]]
    # Once for each wait, however often Claude Code reports it: two tasks and their two reviews.
    assert said == [f"Лимит Claude исчерпан. В 03:45 {name} продолжит работу" for name in ("backren", "checkren") * 2]
    bubbles = {event["state"]["agents"]["backend"]["bubble"] for event in drain(events) if event["type"] == "state"}
    assert "Лимит исчерпан. Продолжу в 03:45" in bubbles


def test_a_lost_connection_shows_in_the_bubble(tmp_path):
    office = make_office(tmp_path)

    def bubble_after(attempt, limit=None):
        office._set_agent("backend", bubble="Пишу app.py")
        office._on_agent_event("backend", {"type": "system", "subtype": "api_retry", "attempt": attempt, "usage_limit": limit})
        return office.agents["backend"]["bubble"]

    assert bubble_after(1) == "Пишу app.py"  # over in a moment, nothing to talk about
    for limit in (None, "soon", {"resets_at": None}, {"resets_at": 1e30}):
        assert bubble_after(3, limit) == "Claude не отвечает. Пробую ещё раз"
    assert not office._log


def test_reading_the_limits_does_not_wait_for_them(fake_claude, tmp_path):
    office = make_office(tmp_path)
    office.refresh_limits()
    office.wait_idle()
    assert fake_claude()[0]["patient"] is False


def test_after_throwing_work_away_the_next_task_waits_for_the_user(fake_claude, tmp_path):
    office = make_office(tmp_path)
    office.add_to_queue("write a.txt: a")
    office.add_to_queue("write b.txt: b")
    office.wait_idle()

    office.throw_away()
    office.wait_idle()
    assert office.task is None and titles(office) == ["write b.txt: b"] and not office.queue_on
    office.add_to_queue("write c.txt: c")  # behind the one that waits, so it waits too
    office.wait_idle()
    assert office.task is None and len(office.queue) == 2
    office.bring_back()
    assert office.task == "write a.txt: a"

    office.throw_away()
    office.start_queue()
    office.wait_idle()

    assert office.task == "write b.txt: b" and titles(office) == ["write c.txt: c"]
    assert not (office.workspace / "a.txt").exists()


def test_the_queue_is_there_after_a_restart_and_waits_for_the_user(fake_claude, tmp_path):
    office = make_office(tmp_path)
    for name in "ab":
        office.add_to_queue(f"write {name}.txt: {name}")
    office.wait_idle()
    office.throw_away()
    office.wait_idle()
    office.close()

    again = make_office(tmp_path)

    assert titles(again) == ["write b.txt: b"] and again.task is None and not again.queue_on
    again.start_queue()
    again.wait_idle()
    assert again.task == "write b.txt: b"


def test_a_restart_with_a_task_under_way_goes_on_after_accept(fake_claude, tmp_path):
    office = make_office(tmp_path)
    for name in "ab":
        office.add_to_queue(f"write {name}.txt: {name}")
    office.wait_idle()
    office.close()

    again = make_office(tmp_path)
    again.accept()
    again.wait_idle()

    assert again.task == "write b.txt: b" and again.queue == []


def test_turning_the_autopilot_on_sets_a_waiting_queue_going(fake_claude, tmp_path):
    office = make_office(tmp_path)
    for name in "ab":
        office.add_to_queue(f"write {name}.txt: {name}")
    office.wait_idle()
    office.throw_away()

    office.set_autopilot(True)
    office.wait_idle(30)

    assert office.task == "write b.txt: b" and office.verdict["approved"]


def test_tasks_can_be_taken_out_and_moved_up(fake_claude, tmp_path):
    office = make_office(tmp_path)
    for name in "abcd":
        office.add_to_queue(f"write {name}.txt: {name}")
    office.wait_idle()
    b, c, d = (item["id"] for item in office.queue)

    office.move_up_in_queue(d)
    office.move_up_in_queue(d)
    office.move_up_in_queue(d)  # already first: nothing happens
    office.remove_from_queue(b)

    assert [item["id"] for item in office.queue] == [d, c]
    with pytest.raises(ValueError, match="уже нет"):
        office.remove_from_queue(b)


def test_ideas_can_wait_in_the_queue_too(fake_claude, tmp_path):
    office = make_office(tmp_path)
    office.generate_ideas("tools")
    office.wait_idle()
    office.start_task("write a.txt: a")
    office.wait_idle()

    office.hand_off(0, later=True)
    office.hand_off(1, "backend", later=True)
    assert titles(office) == ["Habit tracker CLI", "Focus timer page"]
    assert [idea["handed"] for idea in office.ideas] == [True, True, False]
    with pytest.raises(ValueError, match="уже у разработчика"):
        office.hand_off(0, later=True)

    office.remove_from_queue(office.queue[1]["id"])
    assert [idea["handed"] for idea in office.ideas] == [True, False, False]

    office.accept()
    office.wait_idle()
    assert office.task_title == "Habit tracker CLI" and "habits.py" in office.task
    office.throw_away()
    assert [idea["handed"] for idea in office.ideas] == [False, False, False]
    office.bring_back()
    assert [idea["handed"] for idea in office.ideas] == [True, False, False]


def test_the_autopilot_takes_the_queue_before_an_idea(fake_claude, tmp_path):
    office = make_office(tmp_path)
    for name in "ab":
        office.add_to_queue(f"write {name}.txt: {name}")
    office.wait_idle()
    office.throw_away()
    office.generate_ideas("tools")
    office.wait_idle()

    office.set_autopilot(True)
    office.wait_idle(30)

    assert office.task == "write b.txt: b" and not any(idea["handed"] for idea in office.ideas)


def test_a_task_whose_file_is_gone_stays_first_and_says_so(fake_claude, tmp_path):
    office = make_office(tmp_path)
    heard = notices(office)
    office.start_task("write a.txt: a")
    office.wait_idle()
    name = office.save_upload("photo.png", "aGk=")
    office.add_to_queue("write b.txt: b", files=[name])
    (office.workspace / ".rens-office" / "uploads" / name).unlink()

    office.accept()
    office.wait_idle()

    assert office.task is None and titles(office) == ["write b.txt: b"] and not office.queue_on
    assert heard[-1][:2] == ("problem", "office") and "write b.txt: b" in heard[-1][2]
    assert len(office.history) == 1  # the work before it is accepted all the same


def test_attached_files_wait_with_their_task(fake_claude, tmp_path):
    office = make_office(tmp_path)
    office.start_task("write a.txt: a")
    office.wait_idle()
    name = office.save_upload("photo.png", "aGk=")
    office.add_to_queue("write b.txt: b", files=[name])
    office.accept()
    office.wait_idle()

    assert name in fake_claude()[-1]["prompt"]


def test_a_task_for_frontren_waits_for_its_style_search(fake_claude, tmp_path, monkeypatch):
    office = make_office(tmp_path)
    office.start_task("write a.txt: a")
    office.wait_idle()
    office.add_to_queue("write b.txt: b", "frontend")
    pid_file = tmp_path / "child.pid"
    monkeypatch.setenv("FAKE_CLAUDE_HANG", str(pid_file))
    office.propose_styles("a timer")
    wait_for_file(pid_file)
    monkeypatch.delenv("FAKE_CLAUDE_HANG")

    office.accept()
    assert office.task is None and titles(office) == ["write b.txt: b"]
    office.stop("frontend")  # the search ends, and the task starts without another word
    office.wait_idle()

    assert office.task == "write b.txt: b" and office.queue == []


def test_the_queue_has_an_end(fake_claude, tmp_path):
    office = make_office(tmp_path)
    office.start_task("write a.txt: a")
    office.wait_idle()
    for n in range(MAX_QUEUE):
        office.add_to_queue(f"task {n}")

    with pytest.raises(ValueError, match=str(MAX_QUEUE)):
        office.add_to_queue("one too many")
    assert len(office.queue) == MAX_QUEUE


def test_a_saved_queue_is_checked(fake_claude, tmp_path):
    office = make_office(tmp_path)
    office.set_autopilot(False, 5)  # something to save
    office.close()
    good = {"id": "ab12", "text": "write b.txt: b", "title": "b", "developer": "backend", "files": [], "idea": None}
    state = office.workspace / STATE_FILE
    saved = json.loads(state.read_text(encoding="utf-8"))
    saved["queue"] = [
        good, "text", {**good, "developer": "reviewer"}, {**good, "files": None}, {**good, "files": [1]},
        {**good, "text": ""}, {**good, "idea": 3}, {k: v for k, v in good.items() if k != "id"},
    ]
    state.write_text(json.dumps(saved), encoding="utf-8")

    assert Office(office.workspace).queue == [good]


def test_the_queue_over_http(fake_claude, server):  # noqa: F811
    url, office = server
    status, state = post(url, "/api/queue", {"text": "write a.txt: a"})
    assert status == 200
    office.wait_idle()
    post(url, "/api/queue", {"text": "write b.txt: b", "developer": "frontend"})
    status, state = post(url, "/api/queue", {"text": "write c.txt: c"})
    assert [(item["title"], item["developer"]) for item in state["queue"]] == [
        ("write b.txt: b", "frontend"), ("write c.txt: c", "backend"),
    ]

    status, state = post(url, "/api/queue/up", {"id": state["queue"][1]["id"]})
    assert [item["title"] for item in state["queue"]] == ["write c.txt: c", "write b.txt: b"]
    status, state = post(url, "/api/queue/remove", {"id": state["queue"][0]["id"]})
    assert [item["title"] for item in state["queue"]] == ["write b.txt: b"]

    for path, body in [
        ("/api/queue", {"text": "  "}), ("/api/queue", {"text": "x", "developer": "reviewer"}),
        ("/api/queue/up", {"id": "nope"}), ("/api/queue/remove", {}), ("/api/queue/start", {}),
    ]:
        assert post(url, path, body)[0] == 400, (path, body)
    assert len(office.queue) == 1
