"""What the office's console shows and how it ends: a browser closing a tab, and Ctrl+C."""

import signal
from http.server import BaseHTTPRequestHandler

import pytest

from office.server import STOP_SIGNALS, OfficeServer, _stop_serving, server_class

CLIENT = ("127.0.0.1", 50000)


def test_a_dropped_connection_prints_nothing(capsys):
    server = server_class("127.0.0.1")(("127.0.0.1", 0), BaseHTTPRequestHandler)
    try:
        for dropped in (
            ConnectionResetError(10054, "An existing connection was forcibly closed by the remote host"),
            ConnectionAbortedError(10053, "An established connection was aborted"),
            BrokenPipeError(32, "Broken pipe"),
        ):
            try:
                raise dropped
            except OSError:
                server.handle_error(None, CLIENT)
        assert capsys.readouterr().err == ""

        try:
            raise ValueError("a real bug")
        except ValueError:
            server.handle_error(None, CLIENT)
        assert "a real bug" in capsys.readouterr().err  # real errors still show
    finally:
        server.server_close()


def test_the_ipv6_server_is_quiet_too():
    assert issubclass(server_class("::1"), OfficeServer)


def test_only_the_first_signal_ends_the_office():
    before = {name: signal.getsignal(name) for name in STOP_SIGNALS}
    try:
        for name in STOP_SIGNALS:
            signal.signal(name, _stop_serving)
        with pytest.raises(KeyboardInterrupt):
            signal.raise_signal(signal.SIGINT)
        # A second Ctrl+C, or a closing window: the agents are being stopped, and nothing cuts that short.
        for name in STOP_SIGNALS:
            signal.raise_signal(name)
    finally:
        for name, handler in before.items():
            signal.signal(name, handler)
