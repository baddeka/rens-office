"""The office looks at the project's page: a preview for the user, a check before the review, pictures for checkren."""

import json
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

import pytest

from office import eyes
from office.agents import PREVIEW_DIR, STATE_FILE, Office, touches_page
from office.eyes import DESKTOP, find_browser, look

from .test_eyes import BROKEN, GOOD
from .test_office import fake_claude, request, server  # noqa: F401 (fixtures)
from .test_office_features import CLEAN, reviews, work

needs_browser = pytest.mark.skipif(find_browser() is None, reason="no Chrome, Edge or Chromium on this computer")
JSON = {"Content-Type": "application/json"}


@pytest.fixture(autouse=True)
def quick_looks(monkeypatch):
    monkeypatch.setattr(eyes, "SETTLE_SECONDS", 0.1)


def page(tmp_path, monkeypatch, html):
    """Makes the fake developer write `html` as the project's index.html."""
    source = tmp_path / "page.html"
    source.write_text(html, encoding="utf-8")
    monkeypatch.setenv("FAKE_CLAUDE_PAGE", str(source))


@needs_browser
def test_the_office_shows_the_page_a_developer_built(fake_claude, tmp_path, monkeypatch):  # noqa: F811
    page(tmp_path, monkeypatch, GOOD)
    office = Office(tmp_path / "ws", preview_port=8123)
    office.start_task("Make a page", "frontend")
    office.wait_idle(30)

    preview = office.snapshot()["preview"]
    assert (preview["state"], preview["page"], preview["port"]) == ("ready", "index.html", 8123)
    assert preview["shots"] == [{"device": "desktop", "file": "desktop.png"}, {"device": "phone", "file": "phone.png"}]
    assert preview["problems"] == [] and preview["time"] > 0
    assert (tmp_path / "ws" / PREVIEW_DIR / "phone.png").read_bytes()[:4] == b"\x89PNG"
    assert ".rens-office" not in office._git("status", "--porcelain")  # the pictures never reach git

    again = Office(tmp_path / "ws")
    assert again.preview == office.preview  # and they are there when the project is opened again


@needs_browser
def test_a_broken_page_goes_back_without_a_review(fake_claude, tmp_path, monkeypatch):  # noqa: F811
    page(tmp_path, monkeypatch, BROKEN)
    office = Office(tmp_path / "ws")
    office.start_task("Make a page", "frontend")
    office.wait_idle(30)
    assert any("notDefined is not defined" in problem for problem in office.preview["problems"])

    office.request_review()
    office.wait_idle(30)

    assert reviews(fake_claude()) == []  # the model was not asked: the page will change anyway
    verdict = office.verdict
    assert verdict["approved"] is False
    assert verdict["checks"] == [{"command": "the page opens without errors and fits a phone", "passed": False}]
    assert "script error: ReferenceError: notDefined" in verdict["issues"][0]["explanation"]
    assert "wider than the screen" in verdict["issues"][0]["explanation"]
    assert "sh .rens-office/shot" in verdict["issues"][0]["suggestion"]
    assert len(office.preview["faint"]) == 1  # the same text on both screens is listed once

    office.send_rework()
    office.wait_idle(30)
    assert "the page is 326px wider than the screen" in work(fake_claude())[-1]["prompt"]


@needs_browser
def test_checkren_gets_the_pictures_of_a_page_that_opens(fake_claude, tmp_path, monkeypatch):  # noqa: F811
    page(tmp_path, monkeypatch, GOOD)
    monkeypatch.setenv("FAKE_CLAUDE_REVIEW", CLEAN)
    office = Office(tmp_path / "ws")
    office.start_task("Make a page", "frontend")
    office.wait_idle(30)
    office.request_review()
    office.wait_idle(30)

    prompt = reviews(fake_claude())[0]["prompt"]
    assert ".rens-office/preview/desktop.png, .rens-office/preview/phone.png" in prompt
    assert "design-review skill" in prompt
    assert office.verdict["checks"] == [{"command": "the page opens without errors and fits a phone", "passed": True}]
    assert office.verdict["approved"] is True


def test_a_project_without_a_page_has_no_preview_and_no_page_check(fake_claude, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setenv("FAKE_CLAUDE_REVIEW", CLEAN)
    office = Office(tmp_path / "ws")
    office.start_task("Add an API")
    office.wait_idle()
    office.request_review()
    office.wait_idle()

    assert office.preview is None and office.verdict["checks"] == []
    assert "preview/" not in reviews(fake_claude())[0]["prompt"]


def test_no_browser_means_no_page_check_but_the_review_goes_on(fake_claude, tmp_path, monkeypatch):  # noqa: F811
    page(tmp_path, monkeypatch, GOOD)
    monkeypatch.setenv("FAKE_CLAUDE_REVIEW", CLEAN)
    monkeypatch.setattr(eyes, "find_browser", lambda: None)
    office = Office(tmp_path / "ws")
    office.start_task("Make a page", "frontend")
    office.wait_idle()
    assert office.preview["state"] == "no_browser" and "shots" not in office.preview

    office.request_review()
    office.wait_idle()

    assert office.verdict["approved"] is True and office.verdict["checks"] == []


@pytest.mark.parametrize("off", ["flag", "config"])
def test_the_look_can_be_turned_off(fake_claude, tmp_path, monkeypatch, off):  # noqa: F811
    page(tmp_path, monkeypatch, BROKEN)
    monkeypatch.setenv("FAKE_CLAUDE_REVIEW", CLEAN)
    monkeypatch.setattr(eyes, "look", lambda *a, **k: pytest.fail("the page was looked at"))
    office = Office(tmp_path / "ws", look=off != "flag")
    if off == "config":
        (tmp_path / "ws" / ".ai-review.toml").write_text("page_check = false\n")
        monkeypatch.setattr(office, "_show_page", lambda: None)  # the config only speaks of the review
    office.start_task("Make a page", "frontend")
    office.wait_idle()
    office.request_review()
    office.wait_idle()

    assert office.verdict["approved"] is True and office.verdict["checks"] == []


def test_a_change_without_page_files_is_not_looked_at():
    assert not touches_page("diff --git a/app.py b/app.py\n--- a/app.py\n+++ b/app.py\n+x = 1\n")
    assert touches_page("diff --git a/web/a.css b/web/a.css\n--- /dev/null\n+++ b/web/a.css\n+body{}\n")
    assert not touches_page("+++ b/notes.md\n+a line that mentions style.css\n")


def test_a_saved_preview_without_its_pictures_is_dropped(tmp_path):
    folder = tmp_path / "ws"
    (folder / STATE_FILE).parent.mkdir(parents=True)
    saved = {"state": "ready", "page": "index.html", "shots": [{"device": "desktop", "file": "desktop.png"}],
             "problems": [], "faint": [], "time": 1.0}
    (folder / STATE_FILE).write_text(json.dumps({"preview": saved}))

    assert Office(folder).preview is None

    (folder / PREVIEW_DIR).mkdir()
    (folder / PREVIEW_DIR / "desktop.png").write_bytes(b"\x89PNG")
    assert Office(folder).preview == saved
    (folder / STATE_FILE).write_text(json.dumps({"preview": {**saved, "shots": [{"device": "x", "file": "../state.json"}]}}))
    assert Office(folder).preview is None


@pytest.mark.parametrize("shell", ["sh", pytest.param("cmd", marks=pytest.mark.skipif(os.name != "nt", reason="Windows only"))])
def test_every_project_gets_the_shot_tool(tmp_path, shell):
    project = tmp_path / "мой проект"
    Office(project)

    command = ["cmd.exe", "/c", r"chcp 437 >nul & .rens-office\shot.cmd --help"]
    if shell == "sh":  # on Windows, the one that comes with Git
        program = Path(shutil.which("git")).parents[1] / "bin/sh.exe" if os.name == "nt" else "sh"
        command = [program, ".rens-office/shot", "--help"]
    ran = subprocess.run(command, capture_output=True, encoding="utf-8", cwd=project)
    assert ran.returncode == 0 and "click=SELECTOR" in ran.stdout, ran.stderr
    assert Path(sys.executable).as_posix() in (project / ".rens-office/shot.cmd").read_text(encoding="utf-8")


@needs_browser
def test_http_serves_the_pictures_and_looks_again(server, fake_claude, tmp_path, monkeypatch):  # noqa: F811
    base, office = server
    assert request(base + "/preview/desktop.png")[0] == 404

    (office.workspace / "index.html").write_text(GOOD, encoding="utf-8")
    assert request(base + "/api/preview", "POST", {}, JSON)[0] == 200
    office.wait_idle(30)

    with urllib.request.urlopen(base + "/preview/desktop.png", timeout=5) as picture:
        assert picture.status == 200 and picture.headers["Content-Type"] == "image/png"
        assert picture.read()[:4] == b"\x89PNG"
    for path in ["/preview/../state.json", "/preview/..%2fstate.json", "/preview/desktop.txt"]:
        assert request(base + path)[0] == 404


@needs_browser
def test_nothing_an_agent_writes_breaks_the_offices_own_page(fake_claude, server, tmp_path, monkeypatch):  # noqa: F811
    base, office = server
    trap = "<img src=x onerror=\"document.title = 'it ran'\"> " + "W" * 300
    idea = {**dict.fromkeys(("title", "pitch", "why", "ui", "task"), trap), "scope": "small", "developer": "backend"}
    palette = [{"role": trap, "hex": "#ffffff"}, {"role": trap, "hex": "#111111"}]
    references = [{"title": trap, "url": "https://example.com/" + "a" * 300, "take": trap}]
    words = ("name", "mood", "summary", "heading_font", "body_font", "shapes", "components", "fits")
    style = {**dict.fromkeys(words, trap), "palette": palette, "references": references}
    issue = {**dict.fromkeys(("file", "title", "explanation", "suggestion"), trap), "severity": "major", "line": 1}
    monkeypatch.setenv("FAKE_CLAUDE_IDEAS", json.dumps({"ideas": [idea], "recommended": 0}))
    monkeypatch.setenv("FAKE_CLAUDE_STYLES", json.dumps({"directions": [style], "recommended": 0}))
    monkeypatch.setenv("FAKE_CLAUDE_REVIEW", json.dumps({"summary": trap, "issues": [issue]}))
    office.generate_ideas(trap)
    office.propose_styles(trap)
    office.wait_idle()
    office.start_task(trap)
    office.wait_idle()
    office.request_review()
    office.wait_idle()
    office.add_to_queue(trap, "backend")

    shown = "['.idea', '.style', '.issues li', '.queue-task', '.feed li'].filter((s) => document.querySelector(s)).length"
    seen = look(base, tmp_path / "look", steps=["wait=300", f"eval={shown}", "eval=document.title"])

    assert seen.problems() == [] and all(view.overflow == 0 for view in seen.views)
    assert [note.rsplit(" -> ")[-1] for note in seen.notes] == ["5", '"Rens Office"'], seen.notes


# A tab that asks whether to throw the work away loses its connection. Meanwhile the task is accepted
# in another tab, or by the autopilot, and the next one in the queue is done.
AWAY = """(async () => {
  const nap = (ms) => new Promise((done) => setTimeout(done, ms));
  document.querySelectorAll("dialog[open]").forEach((dialog) => dialog.close());
  $("btn-changes").click();
  $("changes-throw").click();
  const asked = !$("changes-sure").hidden;
  events.close();
  await fetch("/api/accept", {method: "POST", headers: {"Content-Type": "application/json"}, body: "{}"});
  await nap(1000);
  connect();
  await nap(500);
  return [asked, state.task, $("changes-dialog").open].join();
})()"""


@needs_browser
def test_the_changes_window_does_not_stay_for_the_next_task(fake_claude, server, tmp_path):  # noqa: F811
    base, office = server
    office.start_task("write a.txt: a")
    office.wait_idle()
    office.add_to_queue("write b.txt: b")

    seen = look(base, tmp_path / "look", devices=(DESKTOP,), steps=[f"eval={AWAY}"])

    assert seen.notes[0].endswith('-> "true,write b.txt: b,false"'), seen.notes


# Someone in a hurry, with an office that takes its time: a task is sent with a double click while its
# file is still on its way, and two more are written, with files of their own, before it is taken. Then
# a line of the queue is crossed out with a double click, and the page is loaded again.
IN_A_HURRY = """(async () => {
  const nap = (ms) => new Promise((done) => setTimeout(done, ms));
  const until = async (test) => {
    while (!test()) await nap(10);
  };
  const quick = window.fetch;
  window.fetch = async (path, ...rest) => {
    if (path === "/api/task") await nap(500);
    return quick(path, ...rest);
  };
  document.querySelectorAll("dialog[open]").forEach((dialog) => dialog.close());
  $("task-input").value = "write b.txt: b";
  attachFiles("task", [new File(["b".repeat(4e6)], "big.txt")]);
  $("btn-task").click();
  $("btn-task").click();
  await until(() => attached.task.length || !onTheirWay.length);
  $("task-input").value = "write c.txt: c";
  attachFiles("task", [new File(["c"], "notes.txt")]);
  await nap(100);
  $("btn-queue").click();
  $("task-input").value = "write d.txt: d";
  attachFiles("task", [new File(["d"], "plan.txt")]);
  await until(() => !onTheirWay.length && state.agents.backend.status === "idle");

  const cross = () => document.querySelector('.queue-button[data-action="remove"]').click();
  const before = $("queue-list").children.length;
  cross();
  await until(() => $("queue-list").children.length < before);
  cross();

  $("task-input").value += ", and I am still writing";
  await until(() => attached.task.length);
  setTimeout(() => location.reload(), 100);
  return "done";
})()"""


@needs_browser
def test_someone_in_a_hurry(fake_claude, server, tmp_path):  # noqa: F811
    base, office = server
    office.start_task("write a.txt: a")
    office.wait_idle()
    office.add_to_queue("write first.txt: 1")
    office.add_to_queue("write second.txt: 2")

    seen = look(base, tmp_path / "look", devices=(DESKTOP,), steps=[
        f"eval={IN_A_HURRY}", "wait=1000", "eval=[$('task-input').value, attached.task].join()"])

    assert seen.notes[-1].endswith('-> "write d.txt: d, and I am still writing,plan.txt"'), seen.notes
    assert [(task["title"], task["files"]) for task in office.queue] == [
        ("write second.txt: 2", []), ("write c.txt: c", ["notes.txt"])]
    [run] = [call for call in fake_claude() if "write b.txt: b" in call["prompt"]]
    assert "big.txt" in run["prompt"]


# Switches the language, then compares the lines that were there with the same ones drawn anew.
SWITCH = """(async () => {
  const lines = () => [...document.querySelectorAll(".feed .who")].map((who) => who.textContent).join();
  const before = lines();
  await post("/api/lang", { lang: lang === "ru" ? "en" : "ru" });
  const after = lines();
  $("feed").replaceChildren(...log.map(logItem));
  return [before === after, after === lines()].join();
})()"""


@needs_browser
def test_the_log_changes_its_language_with_the_page(fake_claude, server, tmp_path):  # noqa: F811
    base, office = server
    office.start_task("write a.txt: a")
    office.wait_idle()

    seen = look(base, tmp_path / "look", devices=(DESKTOP,), steps=[f"eval={SWITCH}"])

    assert seen.notes[0].endswith('-> "false,true"'), seen.notes
