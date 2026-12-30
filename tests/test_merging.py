"""Putting a file together when an undone task and later work meet in it."""

import subprocess

import pytest

from office.merging import put_together, settle

from .conftest import git

HEAD = b"import json\n\n\ndef load():\n    return json.loads(text)\n"


def function(name):
    return f"\n\ndef {name}():\n    return '{name}'\n".encode()


A, B, C, D = map(function, "abcd")


# As git names them: `base` has the change that goes, `ours` is the project now, `theirs` has it gone.
@pytest.mark.parametrize("base, ours, theirs, expected", [
    pytest.param(HEAD + A, HEAD + A + B, HEAD, HEAD + B, id="the first of two"),
    pytest.param(HEAD + A + B, HEAD + A + B + C, HEAD + A, HEAD + A + C, id="the middle one"),
    pytest.param(HEAD + A + B, HEAD + B + C, HEAD + A, HEAD + C, id="another, after the one above it"),
    pytest.param(HEAD + A + B + C, HEAD + A + C + D, HEAD + A + B, HEAD + A + D, id="another, with one above left"),
    pytest.param(HEAD + B, HEAD, HEAD + A + B, HEAD + A, id="back, while the one below is still gone"),
    pytest.param(HEAD, HEAD + A, HEAD + B, HEAD + A + B, id="back, below one added at the same place"),
    pytest.param(HEAD + A + C, HEAD, HEAD + A + B + C, HEAD + B, id="back, with both neighbors gone"),
    pytest.param(HEAD + A + B, HEAD + A + C + B, HEAD, HEAD + C, id="two functions with a later one between them"),
    pytest.param(HEAD + A + B, HEAD + B, HEAD, HEAD, id="part of it is gone already"),
    pytest.param(HEAD, HEAD + b"    # more\n", HEAD + A, HEAD + b"    # more\n" + A, id="back, below a function that grew"),
    pytest.param(HEAD, HEAD + A, HEAD + b"    # more\n", HEAD + b"    # more\n" + A, id="back, into the function above"),
    pytest.param(b"import a\nimport b\nx\n", b"import a\nimport b\nimport c\nx\n", b"import a\nx\n",
                 b"import a\nimport c\nx\n", id="imports"),
    pytest.param(b"class A:\n    x = 1\n\n    def one(self):\n        pass\n",
                 b"class A:\n    x = 1\n\n    def one(self):\n        pass\n\n    def two(self):\n        pass\n",
                 b"class A:\n    x = 1\n", b"class A:\n    x = 1\n\n    def two(self):\n        pass\n", id="methods"),
    pytest.param(b".x {\n  top: 0;\n}\n.a {\n  top: 1px;\n}\n", b".x {\n  top: 0;\n}\n.a {\n  top: 1px;\n}\n.b {\n  top: 1px;\n}\n",
                 b".x {\n  top: 0;\n}\n", b".x {\n  top: 0;\n}\n.b {\n  top: 1px;\n}\n", id="styles"),
    pytest.param(b"a\nNEW\nb\n", b"a\nNEW\nB\n", b"a\nold\nb\n", b"a\nold\nB\n", id="lines next to each other"),
    pytest.param(b"def f(a, b):\n    x()\n", b"def f(a, b):\n    y()\n    z()\n", b"def f(a):\n    x()\n",
                 b"def f(a):\n    y()\n    z()\n", id="a function's first line and the code below it"),
    pytest.param(b"a\nx\nb\n", b"a\nb\n", b"a\nb\n", b"a\nb\n", id="gone on both sides already"),
    pytest.param(HEAD + A[:-1], HEAD + A + B[:-1], HEAD, HEAD + B[:-1], id="no newline at the end"),
    pytest.param(b"", HEAD, b"", HEAD, id="an empty file"),
])
def test_changes_with_lines_of_their_own_go_together(base, ours, theirs, expected):
    assert put_together(base, ours, theirs) == expected
    windows = [text.replace(b"\n", b"\r\n") for text in (base, ours, theirs, expected)]
    assert put_together(*windows[:3]) == windows[3]


@pytest.mark.parametrize("base, ours, theirs", [
    pytest.param(b"a\nNEW\nb\n", b"a\nNEWER\nb\n", b"a\nold\nb\n", id="the same line"),
    pytest.param(HEAD + A, HEAD + A.replace(b"'a'", b"'better'"), HEAD, id="later work inside what goes"),
    pytest.param(HEAD + A, HEAD + A + b"    # more\n", HEAD, id="later work at the end of what goes"),
    pytest.param(HEAD + A, HEAD + b"\n\n@cached\ndef a():\n    return 'a'\n", HEAD, id="later work above what goes"),
    pytest.param(b"if a:\n    b()\nc()\n", b"if a:\n    b()\nelse:\n    d()\nc()\n", b"c()\n", id="another branch of what goes"),
    pytest.param(HEAD + A + B, HEAD + A + b"    # more\n", HEAD + B, id="later work at the end of what goes, in place of the next one"),
    pytest.param(b"x(1)\nf(\n  a,\n)\n", b"x(1)\nf(\n  a,\n  b,\n)\n", b"x(1)\n", id="an argument of a call that goes"),
    pytest.param(HEAD, HEAD + b"    log(1)\n", HEAD + b"    return 2\n", id="more code at the same place"),
    pytest.param(HEAD, HEAD + b"\n    log(1)\n", HEAD + b"\n    return 2\n", id="more code, set apart, at the same place"),
    pytest.param(HEAD, HEAD + A + b"    # better\n", HEAD + A, id="two versions of one function"),
    pytest.param(b"\0a\nx\nb\n", b"\0a\nx\nB\n", b"\0a\nb\n", id="not a text"),
])
def test_changes_of_the_same_lines_need_a_person(base, ours, theirs):
    assert put_together(base, ours, theirs) is None


@pytest.fixture
def merge(tmp_path):
    """Reverts the first change of a file over the second one, up to where git gives up."""
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q")
    git(repo, "config", "core.autocrlf", "false")  # on for everyone with Git for Windows

    def run(path, *versions, prepare=None):
        for number, text in enumerate(versions):
            (repo / path).parent.mkdir(parents=True, exist_ok=True)
            (repo / path).unlink(missing_ok=True)
            if text is not None:
                (repo / path).write_bytes(text)
            if prepare:
                prepare(repo / path, number)
            git(repo, "add", "-A")
            git(repo, "-c", "user.name=x", "-c", "user.email=x@example.com", "commit", "-qm", f"version {number}")
        reverted = subprocess.run(["git", "revert", "--no-commit", "HEAD~1"], cwd=repo, capture_output=True)
        assert reverted.returncode != 0
        return repo

    return run


@pytest.mark.parametrize("path", ["shop.py", "pages/[id] копия.py"])
def test_the_file_git_left_open_is_settled(merge, path):
    repo = merge(path, HEAD, HEAD + A, HEAD + A + B)

    assert settle(repo) == [path]

    assert (repo / path).read_bytes() == HEAD + B
    assert subprocess.run(["git", "show", f":{path}"], cwd=repo, capture_output=True).stdout == HEAD + B


def test_line_endings_the_project_converts_stay_as_they_are(merge):
    crlf = [text.replace(b"\n", b"\r\n") for text in (HEAD, HEAD + A, HEAD + A + B)]
    repo = merge("shop.py", *crlf, prepare=lambda file, _: file.with_name(".gitattributes").write_text("*.py text eol=crlf\n"))

    assert settle(repo) == ["shop.py"]

    assert (repo / "shop.py").read_bytes() == (HEAD + B).replace(b"\n", b"\r\n")
    assert subprocess.run(["git", "show", ":shop.py"], cwd=repo, capture_output=True).stdout == HEAD + B


def test_a_file_that_is_gone_or_not_a_file_is_left_open(merge, tmp_path):
    repo = merge("shop.py", b"x\n", b"y\n", None)
    assert settle(repo) is None
    assert subprocess.run(["git", "ls-files", "--unmerged"], cwd=repo, capture_output=True).stdout


def test_a_link_is_left_open(merge, tmp_path):
    def link(file, number):
        file.unlink()
        file.symlink_to(tmp_path / f"place {number}")

    repo = merge("link", b"one", b"two", b"three", prepare=link)

    assert settle(repo) is None
    assert (repo / "link").is_symlink()
