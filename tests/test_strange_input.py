"""Text and requests no well-behaved program sends: they get an answer, and the office goes on."""

import json
import os
import socket
import sys

import pytest

from office.agents import Office
from office.memory import append_line, write_file
from office.server import _utf8
from reviewer import clean_json

from .test_office import fake_claude, make_office, request, server  # noqa: F401 (fixtures)
from .test_projects import JSON, projects  # noqa: F401 (a fixture)

HALF = "\ud83d"  # the first half of an emoji, which is no text on its own


def test_half_an_emoji_becomes_a_question_mark():
    assert clean_json.loads(r'{"a": ["cut \ud83d", "whole \ud83d\ude80"], "\ud83d": 1}') == {"a": ["cut ?", "whole 🚀"], "?": 1}
    assert clean_json.loads(b'"\xed\xa0\xbd"').strip("?") == ""
    with pytest.raises(json.JSONDecodeError):
        clean_json.loads("{")


@pytest.mark.skipif(os.name == "nt", reason="Windows has no such names")
def test_a_file_name_that_is_no_text_can_be_written_down(tmp_path):
    name = os.fsdecode(b"plan-\xff.txt")  # Linux takes any bytes for a name
    write_file(tmp_path / "state.json", name)
    append_line(tmp_path / "log.jsonl", name)
    assert (tmp_path / "state.json").read_text(encoding="utf-8") == "plan-?.txt"
    assert (tmp_path / "log.jsonl").read_text(encoding="utf-8") == "plan-?.txt\n"


def test_half_an_emoji_in_a_task_does_not_stop_the_office(server):  # noqa: F811
    base, office = server
    status, body = request(base + "/api/task", "POST", {"text": f"a rocket {HALF}", "developer": "backend"}, JSON)
    assert status == 200 and json.loads(body)["task"] == "a rocket ?"
    office.wait_idle()

    office.accept()  # the title goes to git too

    assert json.loads(request(base + "/api/state")[1])["history"][0]["title"] == "a rocket ?"


def test_half_an_emoji_from_an_agent_does_not_stop_the_office(fake_claude, tmp_path, monkeypatch):  # noqa: F811
    idea = {"title": f"Cut {HALF}", "pitch": "p", "why": "w", "scope": "small", "developer": "backend", "ui": "", "task": "t"}
    monkeypatch.setenv("FAKE_CLAUDE_IDEAS", json.dumps({"ideas": [idea] * 3, "recommended": 0, "reason": "r"}))
    office = make_office(tmp_path)

    office.generate_ideas("x")
    office.wait_idle()

    assert office.agents["ideator"]["status"] == "ready" and office.ideas[0]["title"] == "Cut ?"
    assert Office(office.workspace).ideas[0]["title"] == "Cut ?"  # it was saved


@pytest.mark.parametrize("path, headers, body, expected", [
    ("/api/task", {}, b"[" * 100_000, 400),  # deeper than Python reads
    ("/api/task", {}, b"\xff\xfe{", 400),
    ("/api/stop", {"Origin": "http://[bad"}, b"{}", 403),
    ("//[bad/x", {}, b"{}", 404),
])
def test_a_broken_request_gets_an_answer(server, path, headers, body, expected):  # noqa: F811
    host = server[0].removeprefix("http://")
    lines = [f"POST {path} HTTP/1.1", f"Host: {host}", "Connection: close", "Content-Type: application/json"]
    lines.append(f"Content-Length: {len(body)}")
    lines += [f"{name}: {value}" for name, value in headers.items()]
    with socket.create_connection(tuple(host.split(":")), timeout=10) as conn:
        conn.sendall("\r\n".join(lines).encode() + b"\r\n\r\n" + body)
        answer = conn.makefile("rb").read()
    assert answer.split()[1] == str(expected).encode()


def test_a_name_longer_than_any_file_has_is_no_upload(tmp_path, fake_claude):  # noqa: F811
    with pytest.raises(ValueError, match="attached|файл"):
        make_office(tmp_path).start_task("look", files=["🏳️‍🌈" * 60])


@pytest.mark.parametrize("path", ["no-such-project", "~nobody-by-this-name/app", "a\0b", "x" * 5000])
def test_a_path_with_a_slip_makes_no_project(projects, tmp_path, path):  # noqa: F811
    with pytest.raises(ValueError, match="no folder"):
        projects.open(path)
    assert projects.office is None and not projects.root.exists()


@pytest.mark.skipif(sys.platform != "linux", reason="only Linux keeps names that are no text")
def test_a_folder_whose_name_is_no_text_does_not_break_the_list(projects, server, tmp_path):  # noqa: F811
    os.makedirs(os.fsencode(projects.root) + b"/caf\xe9")
    assert json.loads(_utf8(projects.snapshot()))["projects"][0]["name"] == "caf?"


def test_a_path_in_quotes_opens(server, tmp_path):  # noqa: F811
    folder = tmp_path / "my app"
    folder.mkdir()
    base, office = server
    office.wait_idle()
    status, body = request(base + "/api/projects/open", "POST", {"path": f' "{folder}" '}, JSON)
    assert status == 200 and json.loads(body)["project"]["path"] == str(folder.resolve())
    assert (folder / ".git").is_dir()
