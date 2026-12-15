"""How the agents look: picked once by the user, kept with their settings, and drawn by the page."""

import json
import re
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from office.agents import Office
from office.looks import ARTS, EXTRAS, FLOORS, HAIR, SKIN, STYLES, WALLS, clean_looks, clean_room, load_looks
from office.projects import Projects
from office.server import make_handler

from .test_office import request

STATIC = Path(__file__).parent.parent / "office" / "static"
JSON = {"Content-Type": "application/json"}
LOOK = {"style": "long", "hair": "pink", "skin": "deep"}


def test_a_look_is_one_of_the_offered_options():
    assert clean_looks({"backend": LOOK}) == {"backend": LOOK}
    assert clean_looks({"reviewer": {**LOOK, "extra": "<b>"}}) == {"reviewer": LOOK}  # only what it knows
    for bad in (None, [], {}, {"boss": LOOK}, {"backend": {**LOOK, "hair": "#ff0000"}},
                {"backend": {**LOOK, "style": "mohawk"}}, {"backend": "long"}):
        with pytest.raises(ValueError):
            clean_looks(bad)


def test_the_first_time_is_when_nothing_was_saved(tmp_path):
    settings = tmp_path / "settings.json"
    assert load_looks(settings) is None
    settings.write_text(json.dumps({"looks": {"backend": {**LOOK, "skin": "green"}}}))
    assert load_looks(settings) is None  # saved by a version with other options: asked again
    settings.write_text(json.dumps({"looks": {"backend": LOOK}}))
    assert load_looks(settings) == {"backend": LOOK}


def test_looks_are_kept_with_the_other_settings(tmp_path):
    settings = tmp_path / "settings.json"
    Office(tmp_path / "ws", choices_file=settings).set_choice("reviewer", "opus", None)
    projects = Projects(tmp_path / "projects", lambda folder, lang: Office(folder, lang=lang), settings_file=settings)
    assert projects.looks() == {"looks": None, "first_time": True}

    projects.set_looks({"ideator": LOOK})
    with pytest.raises(ValueError, match="hairstyle"):
        projects.set_looks({"ideator": {**LOOK, "style": "mohawk"}})

    saved = json.loads(settings.read_text())
    assert saved["looks"] == {"ideator": LOOK}
    assert saved["agents"]["reviewer"]["model"] == "opus"  # the models stay
    assert projects.looks() == {"looks": {"ideator": LOOK}, "first_time": False}


def test_http_looks(tmp_path):
    projects = Projects(tmp_path / "projects", lambda folder, lang: Office(folder, lang=lang),
                        settings_file=tmp_path / "settings.json")
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(projects))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_port}"
    try:
        status, body = request(base + "/api/looks")
        assert status == 200 and json.loads(body) == {"looks": None, "first_time": True}

        assert request(base + "/api/looks", "POST", {"looks": {"backend": {"style": "x"}}}, JSON)[0] == 400
        status, body = request(base + "/api/looks", "POST", {"looks": {"backend": LOOK}}, JSON)
        assert status == 200 and json.loads(body)["looks"] == {"backend": LOOK}

        assert json.loads(request(base + "/api/looks")[1])["first_time"] is False
    finally:
        httpd.shutdown()
        httpd.server_close()


def keys_of(source: str, name: str) -> set[str]:
    """The keys of a `const NAME = { ... };` object literal in the page's scripts."""
    block = re.search(rf"const {name} = \{{(.*?)\}};", source, re.S).group(1)
    nested = re.findall(r"(\w+): \{", block)  # an object of objects: only its own keys
    return set(nested or re.findall(r"(\w+): ", block))


def test_the_page_draws_and_names_every_option():
    scene = (STATIC / "scene.js").read_text(encoding="utf-8")
    assert keys_of(scene, "LOOK_STYLES") == set(STYLES)
    assert keys_of(scene, "HAIR_COLORS") == set(HAIR)
    assert keys_of(scene, "SKIN_TONES") == set(SKIN)
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    for labels in re.findall(r"\n    looks: \{(.*?)\n    \},", app, re.S):  # once per language
        for group, names in (("styles", STYLES), ("hairs", HAIR), ("skins", SKIN)):
            block = re.search(rf"{group}: \{{(.*?)\}}", labels, re.S).group(1)
            assert set(re.findall(r"(\w+): ", block)) == set(names), group


ROOM = {"wall": "night", "floor": "tiles", "art": "moon", "plant": False, "rug": True, "cat": True}


def test_a_room_is_made_of_the_offered_options():
    assert clean_room(ROOM) == ROOM
    assert clean_room({**ROOM, "disco": True}) == ROOM  # only what it knows
    for bad in (None, {}, {**ROOM, "wall": "gold"}, {**ROOM, "floor": "lava"}, {**ROOM, "art": "selfie"},
                {**ROOM, "cat": "yes"}, {k: v for k, v in ROOM.items() if k != "rug"}):
        with pytest.raises(ValueError):
            clean_room(bad)


def test_the_room_is_kept_beside_the_looks(tmp_path):
    settings = tmp_path / "settings.json"
    projects = Projects(tmp_path / "projects", lambda folder, lang: Office(folder, lang=lang), settings_file=settings)
    assert projects.room() == {"room": None, "first_time": True}

    projects.set_looks({"backend": LOOK})
    projects.set_room(ROOM)
    with pytest.raises(ValueError, match="walls"):
        projects.set_room({**ROOM, "wall": "gold"})

    saved = json.loads(settings.read_text())
    assert saved["room"] == ROOM and saved["looks"] == {"backend": LOOK}
    assert projects.room() == {"room": ROOM, "first_time": False}
    settings.write_text(json.dumps({**saved, "room": {**ROOM, "floor": "lava"}}))
    assert projects.room()["first_time"] is True  # saved by another version: asked again


def test_http_room(tmp_path):
    projects = Projects(tmp_path / "projects", lambda folder, lang: Office(folder, lang=lang),
                        settings_file=tmp_path / "settings.json")
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(projects))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_port}"
    try:
        assert json.loads(request(base + "/api/room")[1]) == {"room": None, "first_time": True}
        assert request(base + "/api/room", "POST", {"room": {**ROOM, "art": "selfie"}}, JSON)[0] == 400
        status, body = request(base + "/api/room", "POST", {"room": ROOM}, JSON)
        assert status == 200 and json.loads(body) == {"room": ROOM, "first_time": False}
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_the_page_draws_and_names_every_part_of_the_room():
    scene = (STATIC / "scene.js").read_text(encoding="utf-8")
    assert keys_of(scene, "WALLS") == set(WALLS)
    assert keys_of(scene, "FLOORS") == set(FLOORS)
    assert set(re.findall(r'"(\w+)"', re.search(r"const ARTS = \[(.*?)\];", scene).group(1))) == set(ARTS)
    assert set(re.findall(r"const DEFAULT_ROOM = \{(.*?)\};", scene)[0].replace(" ", "").split(",")) == {
        "wall:\"sky\"", "floor:\"oak\"", "art:\"landscape\"", "plant:true", "rug:false", "cat:false",
    }
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    rooms = re.findall(r"\n    room: \{(.*?)\n    \},", app, re.S)
    assert len(rooms) == 2  # English and Russian
    for labels in rooms:
        for group, names in (("walls", WALLS), ("floors", FLOORS), ("arts", ARTS), ("extra_names", EXTRAS)):
            block = re.search(rf"{group}: \{{(.*?)\}}", labels, re.S).group(1)
            assert set(re.findall(r"(\w+): ", block)) == set(names), group
