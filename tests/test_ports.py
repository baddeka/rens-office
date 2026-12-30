"""Where the office listens: the running one is found, and another program's port is left alone."""

import contextlib
import json
import socket
import threading
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler
from pathlib import Path

import pytest

from office import server as office_server
from office.server import VERSION, AlreadyRunning, listen, make_handler, page_url

from .test_projects import fake_claude, projects  # noqa: F401

HOST = "127.0.0.1"


class SomethingElse(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_error(404)

    def log_message(self, format, *args):
        pass


class OlderOffice(SomethingElse):
    """An office that was open before an update. Up to 0.9.0 they don't say their version."""

    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"<!doctype html><title>Rens Office</title>")


@contextlib.contextmanager
def running(handler):
    server = listen(HOST, [0], handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield server.server_port
    finally:
        server.shutdown()
        server.server_close()


def test_a_second_start_finds_the_office_that_runs(projects):  # noqa: F811
    with running(make_handler(projects)) as port, pytest.raises(AlreadyRunning, match=page_url(HOST, port)) as found:
        listen(HOST, [port, 0], SomethingElse)
    assert found.value.version == VERSION


def test_a_second_start_shows_that_office_and_says_when_it_is_an_older_one(projects, tmp_path, monkeypatch, capsys):  # noqa: F811
    opened = []
    monkeypatch.setattr(webbrowser, "open", opened.append)
    monkeypatch.setattr(office_server, "CHOICES_FILE", tmp_path / "choices.json")
    monkeypatch.setattr(office_server, "VERSION", "9.9.9")

    for handler in (make_handler(projects), OlderOffice):
        with running(handler) as port:
            assert office_server.main(["--no-skills", "--open", "--projects", str(tmp_path), "--port", str(port)]) == 0

        said, address = capsys.readouterr().out, page_url(HOST, port)
        if handler is OlderOffice:
            assert f"An older version of the office is still open: {address}" in said
            assert opened.pop() == f"{address}/?newer=9.9.9"  # its page says the same
        else:
            assert f"The office is already open: {address}" in said and opened.pop() == address


def test_an_update_does_not_change_the_page_of_an_office_that_is_open(projects, monkeypatch):  # noqa: F811
    with running(make_handler(projects)) as port:
        monkeypatch.setattr(Path, "read_bytes", lambda file: b"the next version")
        with urllib.request.urlopen(page_url(HOST, port), timeout=5) as page:
            assert b"<title>Rens Office" in page.read()
        with urllib.request.urlopen(f"{page_url(HOST, port)}/api/events", timeout=5) as events:
            assert json.loads(events.readline().removeprefix(b"data: ")) == {"type": "version", "version": VERSION}


def test_a_port_of_another_program_is_passed_by(projects):  # noqa: F811
    with running(SomethingElse) as port, socket.create_server((HOST, 0)) as rude:
        threading.Thread(target=_talk_rubbish, args=(rude,), daemon=True).start()

        server = listen(HOST, [port, rude.getsockname()[1], 0], make_handler(projects))

        assert server.server_port not in (port, rude.getsockname()[1])
        server.server_close()


def test_no_port_is_left_or_the_address_is_wrong(projects):  # noqa: F811
    with running(SomethingElse) as port, pytest.raises(OSError):
        listen(HOST, [port], make_handler(projects))
    with pytest.raises(OSError):
        listen("203.0.113.1", [0], make_handler(projects))  # an address this computer does not have


def _talk_rubbish(listener):
    with contextlib.suppress(OSError):
        conn, _ = listener.accept()
        with conn:
            conn.recv(1000)
            conn.sendall(b"220 this is no web server\r\n")
