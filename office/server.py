"""Local web server for the office: `rens-office`, or `rens-office --workspace ./my-project`."""

from __future__ import annotations

import argparse
import contextlib
import errno
import json
import os
import queue
import re
import signal
import socket
import sys
import threading
import urllib.request
import webbrowser
from http import HTTPStatus
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler
from importlib import metadata
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

from reviewer import clean_json
from reviewer.context import ContextError
from reviewer.llm import EFFORTS
from reviewer.output import speak_utf8

from . import account, eyes, preview, taste
from .agents import Office
from .core import Busy
from .i18n import LANGUAGES, t
from .memory import PREVIEW_DIR
from .projects import Projects, default_projects_dir
from .settings import load_setting
from .team import DEVELOPER_TOOLS

STATIC_TYPES = {".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".woff2": "font/woff2"}
# The page, read once: an update can replace these files while this office is open, and it can only serve
# the page of its own version.
STATIC = {
    file.name: file.read_bytes() for file in (Path(__file__).parent / "static").iterdir() if file.suffix in STATIC_TYPES
}
try:
    VERSION = metadata.version("rens-office")
except metadata.PackageNotFoundError:  # run from its folder, without being installed
    VERSION = ""
VERSION_HEADER = "X-Rens-Office"
LOOPBACK_NAMES = {"localhost", "127.0.0.1", "::1"}
WILDCARD_HOSTS = {"", "0.0.0.0", "::"}
# Where the office is, unless --port says otherwise: the next ones are for when another program has
# the first. Every other one, because the open project's page has the port after the office's.
PORTS = range(8000, 8020, 2)
HEARTBEAT_SECONDS = 15
# Every start of the office opens a tab, and an open page holds a connection for its events. A browser
# has six for one address, so a few forgotten tabs would leave none for a button or a new page. Past
# this many, the pages that nobody is looking at let theirs go until someone does.
MANY_PAGES = 4
# The largest request body: an uploaded file of 20 MB is about 27 MB once it is base64 in JSON.
MAX_BODY_BYTES = 28 * 1024 * 1024
# The model and effort picked for each agent on the page, kept between starts.
CHOICES_FILE = Path.home() / ".rens-office.json"
# A client that stops reading (a sleeping laptop, a phone with the page in the background) is
# dropped after this long, instead of holding a thread and piling up events. Above the heartbeat.
SOCKET_TIMEOUT_SECONDS = 60
FORBIDDEN_HOST = "forbidden host: open the page by an allowed name, or start rens-office with --allow-host NAME"
# What ends the office: Ctrl+C, `kill`, and a closed terminal window.
STOP_SIGNALS = [getattr(signal, name) for name in ("SIGINT", "SIGTERM", "SIGHUP") if hasattr(signal, name)]


def allowed_hosts(bind_host: str, extra: list[str] | None = None) -> set[str]:
    """Names the page may be opened by. Any other Host header is refused, which stops DNS rebinding."""
    hosts = set(LOOPBACK_NAMES)
    if bind_host not in WILDCARD_HOSTS:
        hosts.add(bind_host.strip("[]").lower())
    hosts.update(name.strip("[]").lower() for name in extra or [])
    return hosts


def page_url(bind_host: str, port: int) -> str:
    """The address to open in a browser: a wildcard bind is reached through localhost."""
    host = "127.0.0.1" if bind_host in WILDCARD_HOSTS else bind_host.strip("[]")
    return f"http://[{host}]:{port}" if ":" in host else f"http://{host}:{port}"


class OfficeServer(preview.Server):
    # Elsewhere this frees the port of an office that has just ended. On Windows it means sharing the
    # port, so a second office would start beside the first and both would work in the same project.
    allow_reuse_address = os.name != "nt"

    def handle_error(self, request, client_address):
        # A browser that closes a tab or reloads drops its connections, which arrives as a reset
        # (WinError 10054 on Windows) or a broken pipe. Nothing went wrong, so no traceback.
        if isinstance(sys.exc_info()[1], ConnectionError):
            return
        super().handle_error(request, client_address)


class OfficeServer6(OfficeServer):
    address_family = socket.AF_INET6

    def server_bind(self):
        # "::" should take IPv4 too, so the printed 127.0.0.1 address works.
        with contextlib.suppress(OSError, AttributeError):
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        super().server_bind()


def server_class(bind_host: str) -> type[OfficeServer]:
    """The server speaks IPv4 only; an IPv6 address needs an IPv6 socket."""
    return OfficeServer6 if ":" in bind_host else OfficeServer


class AlreadyRunning(Exception):
    """An office is there already, at this address."""

    def __init__(self, address: str, version: str):
        super().__init__(address)
        self.version = version


def listen(bind_host: str, ports, handler) -> OfficeServer:
    """The office's server, on the first of `ports` that no other program has."""
    for port in ports:
        try:
            return server_class(bind_host)((bind_host, port), handler)
        except OSError as e:
            if e.errno not in (errno.EADDRINUSE, errno.EACCES):
                raise  # it is about the address, and no other port would help
            address = page_url(bind_host, port)
            version = _running_office(address)
            if version is not None:
                raise AlreadyRunning(address, version) from None
            if port == ports[-1]:
                raise
    raise AssertionError("no ports to try")


def _running_office(address: str) -> str | None:
    """The version of the Rens Office that has this address, going by the page it serves, or None if it is
    another program. Offices up to 0.9.0 don't say their version: that is ""."""
    direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # a proxy does not know this machine
    try:
        with direct.open(address, timeout=3) as page:
            return page.headers.get(VERSION_HEADER, "") if b"<title>Rens Office" in page.read(4096) else None
    except (OSError, HTTPException):
        return None


def _stop_serving(signum, frame):
    """Ends serve_forever(), and the agents are stopped on the way out. Only the first signal does it:
    a second Ctrl+C, or the next one from a closing window, would cut that short, and the agents,
    which have sessions of their own, would go on working with no office."""
    for name in STOP_SIGNALS:
        signal.signal(name, lambda *_: None)
    raise KeyboardInterrupt


def serve_pages(office, bind_host: str, port: int, hosts: set[str]) -> OfficeServer:
    """Serves the page of the project `office()` has open, on `port` or, if it is taken, on a free one."""

    def root() -> Path | None:
        current = office()
        return current.preview_root() if current else None

    try:
        return preview.serve(root, bind_host, port, hosts, server_class(bind_host))
    except OSError:
        return preview.serve(root, bind_host, 0, hosts, server_class(bind_host))


def _utf8(data: dict) -> bytes:
    """Data as JSON for the page. A file name can hold bytes that are no text; they become "?"."""
    return json.dumps(data, ensure_ascii=False).encode("utf-8", "replace")


def make_handler(projects: Projects, hosts: set[str] = LOOPBACK_NAMES):
    pages: list[queue.Queue] = []  # the open pages' events, on the project list or in the office

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        timeout = SOCKET_TIMEOUT_SECONDS

        def log_message(self, format, *args):  # keep the terminal quiet
            pass

        # The developers can run commands on this machine, so only pages opened by a known name may
        # drive it: a site that points its own domain at this address still sends its own name.
        def _host_allowed(self) -> bool:
            try:
                host = urlsplit(f"//{self.headers.get('Host', '')}").hostname or ""
            except ValueError:
                return False
            return host in hosts

        def _origin_allowed(self) -> bool:
            origin = self.headers.get("Origin")
            try:
                return origin is None or urlsplit(origin).netloc == self.headers.get("Host")
            except ValueError:
                return False

        def _send(self, status: int, body: bytes, content_type: str) -> None:
            self.send_response(status)
            text = content_type.startswith("text/") or content_type == "application/json"
            self.send_header("Content-Type", f"{content_type}; charset=utf-8" if text else content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header(VERSION_HEADER, VERSION)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status: int, data: dict) -> None:
            self._send(status, _utf8(data), "application/json")

        def do_GET(self):
            if not self._host_allowed():
                return self._json(HTTPStatus.FORBIDDEN, {"error": FORBIDDEN_HOST})
            path, _, query = self.path.partition("?")
            if path == "/api/state":
                return self._json(HTTPStatus.OK, projects.snapshot())
            if path == "/api/events":
                return self._events()
            if path == "/api/claude":
                return self._json(HTTPStatus.OK, account.claude_status())
            if path == "/api/looks":
                return self._json(HTTPStatus.OK, projects.looks())
            if path == "/api/room":
                return self._json(HTTPStatus.OK, projects.room())
            if path == "/api/changes":
                # Of the task in progress, or of an accepted one, named by its commit.
                return self._changes(parse_qs(query).get("commit", [None])[0])
            if path.startswith("/preview/"):
                # A screenshot from the office's last look at the open project's page.
                office = projects.office
                name = path.removeprefix("/preview/")
                shot = office.workspace / PREVIEW_DIR / name if office else None
                if shot is None or not re.fullmatch(r"[\w-]+\.png", name) or not shot.is_file():
                    return self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
                return self._send(HTTPStatus.OK, shot.read_bytes(), "image/png")
            name = "index.html" if path == "/" else path.removeprefix("/static/")
            content = STATIC.get(name)
            if content is None:
                return self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
            if name == "index.html":
                projects.greet(self.headers.get("Accept-Language", ""))
                # In the office's language from the start: the page has it before the state comes.
                content = content.replace(b'<html lang="en">', f'<html lang="{projects.lang}">'.encode(), 1)
            self._send(HTTPStatus.OK, content, STATIC_TYPES[Path(name).suffix])

        def _changes(self, commit: str | None) -> None:
            """What the agents changed in a task, for the page to show."""
            office = projects.office
            try:
                if office is None:
                    raise ValueError(t(projects.lang, "no_project"))
                found = office.accepted_changes(commit) if commit else office.changes()
            except (ValueError, ContextError) as e:
                return self._json(HTTPStatus.BAD_REQUEST, {"error": str(e)})
            return self._json(HTTPStatus.OK, found)

        def do_POST(self):
            if not self._host_allowed():
                return self._json(HTTPStatus.FORBIDDEN, {"error": FORBIDDEN_HOST})
            if not self._origin_allowed():
                return self._json(HTTPStatus.FORBIDDEN, {"error": "forbidden origin"})
            # Requiring JSON forces a CORS preflight on cross-site requests, which this server never approves.
            if self.headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
                return self._json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": "expected JSON"})
            if self.headers.get("Transfer-Encoding"):
                # Only a body with a length is read, so one sent in chunks would be left in the connection.
                self.close_connection = True
                return self._json(HTTPStatus.LENGTH_REQUIRED, {"error": "send a Content-Length"})
            try:
                length = int(self.headers.get("Content-Length") or 0)
                if length > MAX_BODY_BYTES:
                    self.close_connection = True  # the body stays unread, so the connection can't be reused
                    return self._json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "request too large"})
                body = clean_json.loads(self.rfile.read(length) or b"{}") if length > 0 else {}
            except (ValueError, RecursionError):  # a bad length or bad JSON
                self.close_connection = True
                return self._json(HTTPStatus.BAD_REQUEST, {"error": "invalid JSON"})
            if not isinstance(body, dict):
                return self._json(HTTPStatus.BAD_REQUEST, {"error": "expected a JSON object"})

            def office() -> Office:
                current = projects.office
                if current is None:
                    raise Busy(t(projects.lang, "no_project"))
                return current

            actions = {
                "/api/projects/new": lambda: projects.create(str(body.get("name", ""))),
                # Windows puts quotes around a path that is copied from a folder's menu.
                "/api/projects/open": lambda: projects.open(str(body.get("path", "")).strip().strip('"')),
                "/api/projects/close": projects.close,
                "/api/lang": lambda: projects.set_language(str(body.get("lang", ""))),
                "/api/looks": lambda: projects.set_looks(body.get("looks")),
                "/api/room": lambda: projects.set_room(body.get("room")),
                "/api/task": lambda: office().start_task(
                    str(body.get("text", "")), str(body.get("developer", "backend")), files=body.get("files")
                ),
                # Files come as base64 in JSON: like every other action, a cross-site page can't send it.
                "/api/upload": lambda: {"name": office().save_upload(str(body.get("name", "")), body.get("data"))},
                "/api/review": lambda: office().request_review(),
                "/api/rework": lambda: office().send_rework(),
                "/api/accept": lambda: office().accept(),
                "/api/go-on": lambda: office().go_on(),
                "/api/throw-away": lambda: office().throw_away(),
                "/api/bring-back": lambda: office().bring_back(),
                "/api/stop": lambda: office().stop(str(body.get("agent", ""))),
                "/api/queue": lambda: office().add_to_queue(
                    str(body.get("text", "")), str(body.get("developer", "backend")), files=body.get("files")
                ),
                "/api/queue/remove": lambda: office().remove_from_queue(body.get("id")),
                "/api/queue/up": lambda: office().move_up_in_queue(body.get("id")),
                "/api/queue/start": lambda: office().start_queue(),
                "/api/answer": lambda: office().answer(body.get("id"), str(body.get("text") or "")),
                "/api/undo": lambda: office().undo(body.get("commit")),
                "/api/redo": lambda: office().redo(body.get("commit")),
                "/api/ideas": lambda: office().generate_ideas(str(body.get("topic", "")), files=body.get("files")),
                "/api/handoff": lambda: office().hand_off(
                    body.get("index"), body.get("developer") or None, later=body.get("later") is True
                ),
                "/api/styles": lambda: office().propose_styles(str(body.get("brief", "")), files=body.get("files")),
                "/api/style": lambda: office().choose_style(body.get("index")),
                "/api/preview": lambda: office().refresh_preview(),
                "/api/limits": lambda: office().refresh_limits(),
                "/api/checks": lambda: office().decide_checks(body.get("allow") is True, body.get("digest")),
                "/api/choice": lambda: office().set_choice(
                    str(body.get("agent", "")), body.get("model") or None, body.get("effort") or None
                ),
                "/api/autopilot": lambda: office().set_autopilot(
                    body.get("enabled") is True, body.get("max_rounds")
                ),
            }
            action = actions.get(self.path.partition("?")[0])
            if action is None:
                return self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
            try:
                result = action()
            except Busy as e:
                return self._json(HTTPStatus.CONFLICT, {"error": str(e)})
            except (ValueError, ContextError) as e:
                return self._json(HTTPStatus.BAD_REQUEST, {"error": str(e)})
            except Exception as e:  # the page should hear about it instead of losing the connection
                print(f"rens-office: {self.path}: {e!r}", file=sys.stderr)
                return self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": f"server error: {e}"})
            # An action answers with what it made (an upload, its name), else with the new state.
            self._json(HTTPStatus.OK, result if result is not None else projects.snapshot())

        def _events(self):
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            # A page follows the open project; on the project list it waits for one to open.
            office = projects.office
            if office is None:
                q, backlog, leave = projects.wait_for_project(), [], projects.stop_waiting
            else:
                (q, backlog), leave = office.subscribe(), office.unsubscribe
            pages.append(q)
            if len(pages) > MANY_PAGES:
                for page in list(pages):
                    page.put({"type": "rest"})
            try:
                self._sse({"type": "version", "version": VERSION})
                self._sse({"type": "state", "state": projects.snapshot()})
                for entry in backlog:
                    self._sse({"type": "log", "entry": entry})
                while True:
                    try:
                        self._sse(q.get(timeout=HEARTBEAT_SECONDS))
                    except queue.Empty:
                        self.wfile.write(b": ping\n\n")
                        self.wfile.flush()
            except OSError:
                pass  # the page went away (a closed tab, a dropped connection)
            finally:
                pages.remove(q)
                leave(q)
                self.close_connection = True

        def _sse(self, event: dict) -> None:
            self.wfile.write(b"data: " + _utf8(event) + b"\n\n")
            self.wfile.flush()

    return Handler


def main(argv: list[str] | None = None) -> int:
    speak_utf8()  # before any agent starts, so what they run speaks it too
    p = argparse.ArgumentParser(
        prog="rens-office",
        description="Four Claude agents in an office: one comes up with ideas, two build them, one reviews the work.",
    )
    p.add_argument(
        "--projects",
        default=str(default_projects_dir()),
        help="folder that holds the projects, one folder each (default: %(default)s)",
    )
    p.add_argument("--workspace", help="open this project folder at start, instead of the project list")
    p.add_argument("--port", type=int, help="default: 8000, or the next free one if another program has it")
    p.add_argument("--host", default="127.0.0.1", help="address to listen on (default: 127.0.0.1)")
    p.add_argument(
        "--allow-host",
        action="append",
        default=[],
        metavar="NAME",
        help="another name the page may be opened by, e.g. a Tailscale name (repeatable)",
    )
    p.add_argument("--model", help="Claude model for all the agents (default: Claude Code's default)")
    p.add_argument("--effort", choices=EFFORTS)
    p.add_argument("--no-bash", action="store_true", help="do not let the developers run shell commands")
    p.add_argument(
        "--lang", choices=LANGUAGES, help="language of the page and the agents (default: the last one chosen, else en)"
    )
    p.add_argument("--no-skills", action="store_true", help="run the agents without the office's skills")
    p.add_argument("--open", action="store_true", help="open the page in the browser once the office is up")
    p.add_argument(
        "--no-preview",
        action="store_true",
        help="do not open the project's page in a browser to show it and to check it before a review",
    )
    args = p.parse_args(argv)
    eyes.share_browser()  # before any agent starts, so they all inherit it

    tools = [tool for tool in DEVELOPER_TOOLS if not (args.no_bash and tool == "Bash")]

    bind_host = args.host.strip("[]")
    hosts = allowed_hosts(bind_host, args.allow_host)
    # Taste Skill, frontren's design skill: fetched once into the cache, else frontren's own skills.
    design_plugin = None if args.no_skills else taste.ensure()

    def open_office(folder: Path, lang: str) -> Office:
        return Office(
            folder,
            model=args.model,
            effort=args.effort,
            developer_tools=tools,
            lang=lang,
            skills=not args.no_skills,
            design_plugin=design_plugin,
            choices_file=CHOICES_FILE,
            look=not args.no_preview,
            preview_port=pages.server_port if pages else None,
        )

    saved_lang = load_setting(CHOICES_FILE, "lang")
    lang = args.lang or (saved_lang if saved_lang in LANGUAGES else None)
    projects = Projects(Path(args.projects).expanduser().resolve(), open_office, lang=lang, settings_file=CHOICES_FILE)
    ports = PORTS if args.port is None else [args.port]
    try:
        server = listen(bind_host, ports, make_handler(projects, hosts))
    except AlreadyRunning as running:
        # A second click on the shortcut shows the office that is there. It may be from before an update.
        same = running.version == VERSION
        print(t(projects.lang, "already_running" if same else "older_running", address=running))
        if args.open:
            webbrowser.open(str(running) if same else f"{running}/?newer={quote(VERSION)}")
        return 0
    except OSError as e:
        print(f"rens-office: cannot listen on port {ports[0]}: {e.strerror or e}", file=sys.stderr)
        return 1
    # The open project's page, served for the user on a port of its own: a page built by an agent
    # must not share an origin with the office, which would let its scripts give the office orders.
    pages = None if args.no_preview else serve_pages(lambda: projects.office, bind_host, server.server_port + 1, hosts)
    if args.workspace:
        try:
            projects.open(args.workspace, new=True)
        except (ValueError, ContextError) as e:
            print(f"rens-office: {e}", file=sys.stderr)
            return 2
    address = page_url(bind_host, server.server_port)
    if args.port is None and server.server_port != ports[0]:
        print(t(projects.lang, "port_taken", port=ports[0]))
    print(f"Rens Office: {address}  (projects: {projects.root})")
    threading.Thread(target=_say_if_claude_is_not_ready, args=(projects.lang,), daemon=True).start()
    if args.open:
        threading.Timer(0.5, webbrowser.open, [address]).start()
    if bind_host not in LOOPBACK_NAMES:
        print("warning: listening beyond this machine; anyone who can reach it can run the developers", file=sys.stderr)
    for name in STOP_SIGNALS:
        signal.signal(name, _stop_serving)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        # The agents' processes have their own sessions, so they would outlive the office.
        projects.shutdown()
        server.server_close()
        if pages is not None:
            pages.shutdown()
            pages.server_close()
    return 0


def _say_if_claude_is_not_ready(lang: str) -> None:
    """A line in the terminal when the agents can't work yet; the page shows the same."""
    status = account.claude_status()
    if not status["installed"]:
        print(t(lang, "claude_missing"), file=sys.stderr)
    elif status["signed_in"] is False:
        print(t(lang, "claude_signed_out"), file=sys.stderr)


if __name__ == "__main__":
    sys.exit(main())
