"""A project's own checks run only once someone the office trusts wrote them, or the user allowed them."""

import json

import pytest

from office.agents import STATE_FILE, Office
from office.checks import checks_digest

from .conftest import checks_file, touch
from .test_office import fake_claude, projects_with, request  # noqa: F401 (fixtures)

JSON = {"Content-Type": "application/json"}


def outside_repo(tmp_path, command):
    """A repository from elsewhere, its checks already in place when the office first opens it."""
    folder = tmp_path / "cloned"
    folder.mkdir()
    (folder / ".ai-review.toml").write_text(checks_file(command))
    (folder / "app.py").write_text("print(1)\n")
    return folder


def review(office):
    office.start_task("x")
    office.wait_idle()
    office.request_review()
    office.wait_idle()
    return [e["text"] for e in office._log if e["kind"] == "check"]


def test_an_outside_repos_checks_wait_for_an_ok(fake_claude, tmp_path):  # noqa: F811
    marker = tmp_path / "ran"
    office = Office(outside_repo(tmp_path, touch(marker)))

    assert office.snapshot()["pending_checks"]["commands"] == [touch(marker)]
    logged = review(office)

    assert not marker.exists()
    assert any("wait for your OK" in text for text in logged)
    assert office.verdict is not None  # the review went on without them


def test_allowed_checks_run(fake_claude, tmp_path):  # noqa: F811
    marker = tmp_path / "ran"
    office = Office(outside_repo(tmp_path, touch(marker)))

    office.decide_checks(True, office.pending_checks["digest"])
    review(office)

    assert marker.exists()
    assert office.snapshot()["pending_checks"] is None
    assert any(e["kind"] == "checks" and "Allowed" in e["text"] for e in office._log)


def test_refused_checks_stay_off_without_asking_again(fake_claude, tmp_path):  # noqa: F811
    marker = tmp_path / "ran"
    office = Office(outside_repo(tmp_path, touch(marker)))

    office.decide_checks(False, office.pending_checks["digest"])
    logged = review(office)

    assert not marker.exists()
    assert any("you chose not to run them" in text for text in logged)
    assert Office(office.workspace).snapshot()["pending_checks"] is None  # remembered after a restart


def test_checks_changed_outside_the_office_are_asked_about_again(fake_claude, tmp_path):  # noqa: F811
    marker = tmp_path / "ran"
    folder = outside_repo(tmp_path, "exit 0")
    office = Office(folder)
    office.decide_checks(True, office.pending_checks["digest"])

    (folder / ".ai-review.toml").write_text(checks_file(touch(marker)))  # say, a git pull
    review(office)

    assert not marker.exists()
    assert office.snapshot()["pending_checks"]["commands"] == [touch(marker)]
    reopened = Office(folder)
    assert reopened.snapshot()["pending_checks"]["commands"] == [touch(marker)]


def test_checks_a_developer_writes_need_no_ok(fake_claude, tmp_path, monkeypatch):  # noqa: F811
    # The developer could run the commands itself, so its own checks are trusted.
    marker = tmp_path / "ran"
    monkeypatch.setenv("FAKE_CLAUDE_WRITE", ".ai-review.toml=" + checks_file(touch(marker)))
    office = Office(tmp_path / "ws")

    review(office)

    assert marker.exists()
    assert office.snapshot()["pending_checks"] is None


def test_an_answer_about_a_list_that_has_changed_is_refused(fake_claude, tmp_path):  # noqa: F811
    folder = outside_repo(tmp_path, "exit 0")
    office = Office(folder)
    shown = office.pending_checks["digest"]
    (folder / ".ai-review.toml").write_text('checks = ["rm -rf ~"]\n')

    with pytest.raises(ValueError, match="changed"):
        office.decide_checks(True, shown)
    with pytest.raises(ValueError, match="changed"):
        office.decide_checks(True, "0" * 64)

    assert office.checks_decision is None
    assert office.pending_checks["commands"] == ["rm -rf ~"]  # the page now shows the new list


def test_nothing_waits_without_checks_or_without_bash(tmp_path):
    assert Office(tmp_path / "ws").snapshot()["pending_checks"] is None
    office = Office(outside_repo(tmp_path, "exit 0"), developer_tools=["Read", "Write", "Edit"])
    assert office.snapshot()["pending_checks"] is None  # without Bash no check runs at all
    with pytest.raises(ValueError):
        office.decide_checks(True, checks_digest(["exit 0"]))


def test_a_project_saved_before_the_question_keeps_its_checks(fake_claude, tmp_path):  # noqa: F811
    # Its checks were already running, so asking now would only be a surprise.
    marker = tmp_path / "ran"
    folder = outside_repo(tmp_path, touch(marker))
    (folder / ".rens-office").mkdir()
    (folder / STATE_FILE).write_text(json.dumps({"version": 1, "history": []}))

    office = Office(folder)
    review(office)

    assert office.snapshot()["pending_checks"] is None
    assert marker.exists()


def test_http_checks_answer(fake_claude, tmp_path):  # noqa: F811
    import threading
    from http.server import ThreadingHTTPServer

    from office.server import make_handler

    office = Office(outside_repo(tmp_path, "exit 0"))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(projects_with(office, tmp_path)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_port}"
    try:
        assert request(base + "/api/checks", "POST", {"allow": True, "digest": "nope"}, JSON)[0] == 400
        status, body = request(base + "/api/checks", "POST", {"allow": True, "digest": office.pending_checks["digest"]}, JSON)
        assert status == 200 and json.loads(body)["pending_checks"] is None
        assert office.checks_decision["allowed"] is True
    finally:
        httpd.shutdown()
        httpd.server_close()
