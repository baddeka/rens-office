"""The launchers' update step: tagged releases only, and only after a yes (scripts/update.sh, scripts/update.cmd)."""

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from .terminal import WINDOWS, Terminal

ROOT = Path(__file__).parent.parent
LAUNCHER = "Rens Office.bat" if WINDOWS else "rens-office.sh"
IDENTITY = ["-c", "user.name=t", "-c", "user.email=t@example.com"]


def git(cwd, *args):
    return subprocess.run(["git", *IDENTITY, *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def release(origin: Path, version: str, tag: bool = True) -> None:
    """A commit with the real launcher up to its update step; after that it only says which version it is."""
    top = re.split(rb"(?m)^(?=(?:#|rem) uv brings)", (ROOT / LAUNCHER).read_bytes())[0]
    (origin / LAUNCHER).write_bytes(top + f"echo started {version}\n".encode())
    shutil.copy(ROOT / ".gitattributes", origin)  # Windows needs its own line ends in these files
    shutil.copytree(ROOT / "scripts", origin / "scripts", dirs_exist_ok=True)
    git(origin, "add", "-A")
    git(origin, "commit", "-qm", f"Release {version}: what changed")
    if tag:
        git(origin, "tag", version)


@pytest.fixture
def copy(tmp_path):
    """An installed copy of the office, cloned from an origin that has v0.1.0."""
    origin = tmp_path / "origin"
    origin.mkdir()
    git(origin, "init", "-q", "-b", "main")
    release(origin, "v0.1.0")
    installed = tmp_path / "rens office"
    git(tmp_path, "clone", "-q", str(origin), str(installed))
    return origin, installed


def command(installed: Path) -> list[str]:
    return ["cmd.exe", "/c", str(installed / LAUNCHER)] if WINDOWS else ["sh", str(installed / LAUNCHER)]


def start(installed: Path, update: str | None = None) -> str:
    """What the launcher says when it runs where nobody can answer a question."""
    env = {**os.environ, "RENS_OFFICE_UPDATE": update} if update else {
        k: v for k, v in os.environ.items() if k != "RENS_OFFICE_UPDATE"
    }
    ran = subprocess.run(command(installed), cwd=installed.parent, env=env, stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return ran.stdout.decode("utf-8", "replace")


def version(installed: Path) -> str:
    return git(installed, "describe", "--tags")


def test_a_new_release_is_installed_on_a_yes_and_the_new_launcher_starts(copy):
    origin, installed = copy
    release(origin, "v0.2.0")

    said = start(installed, "yes")

    assert "Rens Office v0.2.0 is out" in said and "Release v0.2.0: what changed" in said
    assert version(installed) == "v0.2.0"
    assert "started v0.2.0" in said  # the new launcher, started afresh
    assert "started v0.1.0" not in said


def test_without_a_terminal_to_ask_in_nothing_changes(copy):
    origin, installed = copy
    release(origin, "v0.2.0")

    said = start(installed)

    assert "Rens Office v0.2.0 is out" in said
    assert ("Keeping this version" if WINDOWS else "Not updating without a yes") in said
    assert version(installed) == "v0.1.0"
    assert "started v0.1.0" in said


def test_commits_on_main_without_a_release_are_never_installed(copy):
    origin, installed = copy
    release(origin, "unreleased", tag=False)

    said = start(installed, "yes")

    assert version(installed) == "v0.1.0"
    assert "is out" not in said


def test_a_copy_ahead_of_the_newest_release_stays_where_it_is(copy):
    origin, installed = copy
    release(origin, "unreleased", tag=False)
    git(installed, "pull", "-q", "--ff-only")  # as the launchers before releases did

    said = start(installed, "yes")

    assert "is out" not in said
    assert "started unreleased" in said


def test_no_release_at_all_keeps_the_copy(tmp_path):
    origin = tmp_path / "origin"
    origin.mkdir()
    git(origin, "init", "-q", "-b", "main")
    release(origin, "first", tag=False)
    git(tmp_path, "clone", "-q", str(origin), str(tmp_path / "copy"))

    said = start(tmp_path / "copy", "yes")

    assert "No release yet" in said and "started first" in said


def test_updates_can_be_turned_off(copy):
    origin, installed = copy
    release(origin, "v0.2.0")

    said = start(installed, "no")

    assert "Checking" not in said and "started v0.1.0" in said
    assert version(installed) == "v0.1.0"


def test_without_the_internet_the_version_that_is_there_starts(copy):
    origin, installed = copy
    git(installed, "remote", "set-url", "origin", str(origin) + "-gone")

    said = start(installed, "yes")

    assert "Could not check for updates" in said and "started v0.1.0" in said


def test_local_changes_keep_the_version_that_is_there(copy):
    origin, installed = copy
    release(origin, "v0.2.0")
    with open(installed / LAUNCHER, "ab") as launcher:
        launcher.write(b"echo my own change\n")

    said = start(installed, "yes")

    assert "Could not update" in said
    assert version(installed) == "v0.1.0"
    assert "started v0.1.0" in said and "my own change" in said


# On Windows one key answers; elsewhere the answer ends with Enter, and Enter alone is a yes.
YES = ["y", "Y", "1"] if WINDOWS else ["\r", "y\r", "Yes\r", "1\r", "да\r"]
NO = ["n", "N", "2"] if WINDOWS else ["n\r", "No\r", "2\r", "нет\r", "later\r"]


@pytest.mark.parametrize(("keys", "after"), [(k, "v0.2.0") for k in YES] + [(k, "v0.1.0") for k in NO])
def test_in_a_terminal_it_asks_and_only_a_yes_changes_anything(copy, monkeypatch, keys, after):
    origin, installed = copy
    release(origin, "v0.2.0")
    monkeypatch.delenv("RENS_OFFICE_UPDATE", raising=False)
    window = Terminal(command(installed), cwd=installed.parent)
    try:
        window.wait_for("Update now?")
        assert version(installed) == "v0.1.0"  # nothing before the answer
        window.press(keys)
        said = window.finish()
    finally:
        window.close()

    assert version(installed) == after
    assert f"started {after}" in said and said.count("started v") == 1
    assert "not recognized" not in said


def test_windows_can_read_every_line_of_its_scripts():
    """cmd takes "rem---" for the name of a program, and reads these files in whatever alphabet the console has."""
    for path in [*ROOT.glob("*.bat"), *ROOT.glob("scripts/*.cmd"), ROOT / "install.ps1"]:
        lines = path.read_bytes().decode("ascii").splitlines()
        if path.suffix != ".ps1":
            assert not [line for line in lines if re.match(r"\s*@?rem[^\s]", line, re.I)], path.name


def test_the_launchers_before_releases_go_on_in_the_new_file_after_their_last_git_pull():
    """They pulled while they ran, and Windows then reads on at the same byte: the end of a line, before the set-up."""
    launcher = (ROOT / "Rens Office.bat").read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")

    assert launcher[623:].startswith(b"\r\nrem uv brings its own Python")
