"""How the agents look: picked once by the user, kept with their settings, and drawn by the page."""

import json
import re
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from office.agents import Office
from office.looks import HAIR, SKIN, STYLES, clean_looks, load_looks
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
    return set(re.findall(r"(\w+): ", block))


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
