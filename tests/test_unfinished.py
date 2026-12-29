"""Work that was cut short: the office says so, and the developer can go on with it."""

import json

import pytest

from office.memory import STATE_FILE

from .test_office import fake_claude, make_office, server, request, wait_for_file  # noqa: F401 (fixtures)
from .test_questions import ASK

NO = {"summary": "The timer never stops.", "issues": [{
    "severity": "major", "file": "app.py", "line": 1, "title": "Never stops", "explanation": "e", "suggestion": "s"}]}


def stop_midway(office, tmp_path, monkeypatch, start):
    """Runs `start` with a developer that never finishes, and stops the developer."""
    pid_file = tmp_path / "child.pid"
    pid_file.unlink(missing_ok=True)
    monkeypatch.setenv("FAKE_CLAUDE_HANG", str(pid_file))
    start()
    wait_for_file(pid_file)
    office.stop(office.owner)
    office.wait_idle()
    monkeypatch.delenv("FAKE_CLAUDE_HANG")


@pytest.mark.parametrize("way", ["stopped", "failed"])
def test_a_task_cut_short_is_not_ready_and_can_go_on(fake_claude, tmp_path, monkeypatch, way):
    office = make_office(tmp_path)
    attached = office.save_upload("plan.txt", "cGxhbg==")
    task = "write notes.txt: hi"
    if way == "stopped":
        stop_midway(office, tmp_path, monkeypatch, lambda: office.start_task(task, files=[attached]))
    else:
        monkeypatch.setenv("FAKE_CLAUDE_FAIL", "1")
        office.start_task(task, files=[attached])
        office.wait_idle()
        monkeypatch.delenv("FAKE_CLAUDE_FAIL")
    assert office.snapshot()["unfinished"] is True

    office.go_on()
    office.wait_idle()

    # The developer hears the whole request again, the attached file too.
    prompt = fake_claude()[-1]["prompt"]
    assert "прервали" in prompt and task in prompt and "plan.txt" in prompt
    assert (office.workspace / "notes.txt").read_text() == "hi\n"
    assert office.snapshot()["unfinished"] is False
    with pytest.raises(ValueError, match="продолжать нечего"):
        office.go_on()


def test_the_office_closing_midway_leaves_the_work_to_go_on(fake_claude, tmp_path, monkeypatch):
    pid_file = tmp_path / "child.pid"
    monkeypatch.setenv("FAKE_CLAUDE_HANG", str(pid_file))
    office = make_office(tmp_path)
    office.start_task("write notes.txt: hi", "frontend")
    wait_for_file(pid_file)
    saved = (office.workspace / STATE_FILE).read_text(encoding="utf-8")  # as a power cut would leave it
    office.close()
    (office.workspace / STATE_FILE).write_text(saved, encoding="utf-8")
    monkeypatch.delenv("FAKE_CLAUDE_HANG")

    again = make_office(tmp_path)
    assert again.snapshot()["unfinished"] is True
    assert "Продолжить" in again.agents["frontend"]["bubble"]
    again.go_on()
    again.wait_idle()
    assert (again.workspace / "notes.txt").read_text() == "hi\n"
    assert again.snapshot()["unfinished"] is False


def test_the_autopilot_finishes_the_work_before_calling_checkren(fake_claude, tmp_path, monkeypatch):
    office = make_office(tmp_path)
    office.set_autopilot(True)
    stop_midway(office, tmp_path, monkeypatch, lambda: office.start_task("write notes.txt: hi"))
    assert office.autopilot["halted"] == "stopped" and office.verdict is None

    office.set_autopilot(False)
    office.set_autopilot(True)
    office.wait_idle()

    assert (office.workspace / "notes.txt").read_text() == "hi\n"
    assert office.verdict["approved"] and office.autopilot["halted"] == "approved"


def test_going_on_by_hand_sets_the_autopilot_going_again(fake_claude, tmp_path, monkeypatch):
    office = make_office(tmp_path)
    office.set_autopilot(True)
    stop_midway(office, tmp_path, monkeypatch, lambda: office.start_task("write notes.txt: hi"))

    office.go_on()
    office.wait_idle()

    assert office.verdict["approved"] and office.autopilot["halted"] == "approved"


def test_going_on_after_two_interruptions_repeats_the_request_once(fake_claude, tmp_path, monkeypatch):
    office = make_office(tmp_path)
    stop_midway(office, tmp_path, monkeypatch, lambda: office.start_task("write notes.txt: hi"))
    stop_midway(office, tmp_path, monkeypatch, office.go_on)
    office.go_on()
    office.wait_idle()
    prompt = fake_claude()[-1]["prompt"]
    assert prompt.count("Твою работу прервали") == prompt.count("write notes.txt: hi") == 1


def test_an_answer_and_review_notes_are_not_lost_midway(fake_claude, tmp_path, monkeypatch):
    office = make_office(tmp_path)
    monkeypatch.setenv("FAKE_CLAUDE_ASK", ASK)
    office.start_task("write notes.txt: hi")
    office.wait_idle()
    assert office.snapshot()["unfinished"] is False  # it waits for an answer, nothing was cut short
    monkeypatch.delenv("FAKE_CLAUDE_ASK")
    stop_midway(office, tmp_path, monkeypatch, lambda: office.answer(office.question["id"], "In a database"))
    office.go_on()
    office.wait_idle()
    assert "In a database" in fake_claude()[-1]["prompt"]

    monkeypatch.setenv("FAKE_CLAUDE_REVIEW", json.dumps(NO))
    office.request_review()
    office.wait_idle()
    stop_midway(office, tmp_path, monkeypatch, office.send_rework)
    office.go_on()
    office.wait_idle()
    assert "Never stops" in fake_claude()[-1]["prompt"]


def test_a_review_of_interrupted_work_settles_it(fake_claude, tmp_path, monkeypatch):
    office = make_office(tmp_path)
    (office.workspace / "half.txt").write_text("half")
    stop_midway(office, tmp_path, monkeypatch, lambda: office.start_task("write notes.txt: hi"))
    (office.workspace / "half.txt").write_text("half done")
    monkeypatch.setenv("FAKE_CLAUDE_REVIEW", json.dumps(NO))
    office.request_review()
    office.wait_idle()
    assert office.verdict and office.snapshot()["unfinished"] is False


@pytest.mark.parametrize("way", ["accept", "throw away"])
def test_accepted_or_thrown_away_work_is_not_unfinished(fake_claude, tmp_path, monkeypatch, way):
    office = make_office(tmp_path)
    stop_midway(office, tmp_path, monkeypatch, lambda: office.start_task("write notes.txt: hi"))
    office.accept() if way == "accept" else office.throw_away()
    office.wait_idle()
    assert office.snapshot()["unfinished"] is False
    if way == "throw away":
        office.bring_back()
        office.wait_idle()
        assert office.snapshot()["unfinished"] is True  # it comes back as it was


def test_a_damaged_note_about_interrupted_work_is_ignored(fake_claude, tmp_path):
    office = make_office(tmp_path)
    office.start_task("write notes.txt: hi")
    office.wait_idle()
    office.close()
    state = office.workspace / STATE_FILE
    state.write_text(json.dumps({**json.loads(state.read_text(encoding="utf-8")), "unfinished": 5}), encoding="utf-8")
    assert make_office(tmp_path).snapshot()["unfinished"] is False


def test_http_goes_on(server, fake_claude, tmp_path, monkeypatch):  # noqa: F811
    base, office = server
    headers = {"Content-Type": "application/json"}
    assert request(base + "/api/go-on", "POST", {}, headers)[0] == 400
    stop_midway(office, tmp_path, monkeypatch, lambda: office.start_task("write notes.txt: hi"))
    assert request(base + "/api/go-on", "POST", {}, headers)[0] == 200
    office.wait_idle()
    assert (office.workspace / "notes.txt").read_text() == "hi\n"
