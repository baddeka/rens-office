"""The launcher's update step: tagged releases only, and only after a yes (scripts/update.sh)."""

import os
import subprocess
from pathlib import Path

import pytest

UPDATE = Path(__file__).parent.parent / "scripts" / "update.sh"
IDENTITY = ["-c", "user.name=t", "-c", "user.email=t@example.com"]


def git(cwd, *args):
    return subprocess.run(["git", *IDENTITY, *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def release(origin: Path, version: str, tag: bool = True) -> None:
    """A commit whose launcher says which version it is, tagged as that release."""
    (origin / "rens-office.sh").write_text(f'echo "started {version}"\n')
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
    installed = tmp_path / "rens-office"
    git(tmp_path, "clone", "-q", str(origin), str(installed))
    return origin, installed


def start(installed: Path, answer: str | None = None) -> subprocess.CompletedProcess:
    """Runs the update step the way rens-office.sh does; its stdin is not a terminal."""
    env = {**os.environ, "RENS_OFFICE_UPDATE": answer} if answer else {
        k: v for k, v in os.environ.items() if k != "RENS_OFFICE_UPDATE"
    }
    script = f'. "{UPDATE}"; rens_update; echo "the old launcher goes on"'
    return subprocess.run(["sh", "-c", script], cwd=installed, env=env, capture_output=True, text=True,
                          stdin=subprocess.DEVNULL)


def test_a_new_release_is_installed_on_a_yes_and_the_new_launcher_starts(copy):
    origin, installed = copy
    release(origin, "v0.2.0")

    done = start(installed, "yes")

    assert "Rens Office v0.2.0 is out" in done.stdout and "Release v0.2.0: what changed" in done.stdout
    assert git(installed, "describe", "--tags") == "v0.2.0"
    assert "started v0.2.0" in done.stdout  # the new launcher, started afresh
    assert "the old launcher goes on" not in done.stdout


def test_without_a_terminal_to_ask_in_nothing_changes(copy):
    origin, installed = copy
    release(origin, "v0.2.0")

    done = start(installed)

    assert "Not updating without a yes" in done.stdout
    assert git(installed, "describe", "--tags") == "v0.1.0"
    assert "the old launcher goes on" in done.stdout


def test_commits_on_main_without_a_release_are_never_installed(copy):
    origin, installed = copy
    release(origin, "unreleased", tag=False)

    done = start(installed, "yes")

    assert git(installed, "describe", "--tags") == "v0.1.0"
    assert "is out" not in done.stdout


def test_a_copy_ahead_of_the_newest_release_stays_where_it_is(copy):
    origin, installed = copy
    release(origin, "unreleased", tag=False)
    git(installed, "pull", "-q", "--ff-only")  # as the launchers before releases did

    done = start(installed, "yes")

    assert "is out" not in done.stdout
    assert (installed / "rens-office.sh").read_text() == 'echo "started unreleased"\n'


def test_no_release_at_all_keeps_the_copy(tmp_path):
    origin = tmp_path / "origin"
    origin.mkdir()
    git(origin, "init", "-q", "-b", "main")
    release(origin, "first", tag=False)
    git(tmp_path, "clone", "-q", str(origin), str(tmp_path / "copy"))

    done = start(tmp_path / "copy", "yes")

    assert "No release yet" in done.stdout and "the old launcher goes on" in done.stdout


def test_updates_can_be_turned_off(copy):
    origin, installed = copy
    release(origin, "v0.2.0")

    done = start(installed, "no")

    assert "Checking" not in done.stdout
    assert git(installed, "describe", "--tags") == "v0.1.0"


def test_local_changes_keep_the_version_that_is_there(copy):
    origin, installed = copy
    release(origin, "v0.2.0")
    (installed / "rens-office.sh").write_text("echo my own change\n")

    done = start(installed, "yes")

    assert "Could not update" in done.stdout
    assert git(installed, "describe", "--tags") == "v0.1.0"
    assert (installed / "rens-office.sh").read_text() == "echo my own change\n"


@pytest.mark.parametrize(("typed", "version"), [(b"\n", "v0.2.0"), (b"n\n", "v0.1.0")])
def test_in_a_terminal_it_asks_and_enter_means_yes(copy, typed, version):
    origin, installed = copy
    release(origin, "v0.2.0")
    pty = pytest.importorskip("pty")  # not on Windows
    leader, follower = pty.openpty()
    env = {k: v for k, v in os.environ.items() if k != "RENS_OFFICE_UPDATE"}
    with subprocess.Popen(["sh", "-c", f'. "{UPDATE}"; rens_update'], cwd=installed, env=env, stdin=follower,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as proc:
        os.close(follower)
        os.write(leader, typed)
        out = proc.communicate(timeout=60)[0].decode()
    os.close(leader)

    assert "Update now? [Y/n]" in out
    assert git(installed, "describe", "--tags") == version
