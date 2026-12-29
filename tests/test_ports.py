"""Where the office listens: the running one is found, and another program's port is left alone."""

import contextlib
import socket
import threading
from http.server import BaseHTTPRequestHandler

import pytest

from office.server import AlreadyRunning, listen, make_handler, page_url

from .test_projects import fake_claude, projects  # noqa: F401

HOST = "127.0.0.1"


class SomethingElse(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_error(404)

    def log_message(self, format, *args):
        pass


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
    with running(make_handler(projects)) as port, pytest.raises(AlreadyRunning, match=page_url(HOST, port)):
        listen(HOST, [port, 0], SomethingElse)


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
