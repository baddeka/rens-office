"""A developer's question: asking it, answering it, and what waits meanwhile."""

import json

import pytest

from office.agents import Office
from office.memory import STATE_FILE, SUMMARY_FILE
from office.questions import MAX_OPTIONS, split_question

from .test_office import fake_claude, make_office, request, server  # noqa: F401 (fixtures)
from .test_queue import notices, post, titles

ASK = "Where should the notes live?\n- In a file: works offline\n- In a database: search is faster"


@pytest.fixture
def asking(fake_claude, tmp_path, monkeypatch):
    """An office whose backren has just asked a question instead of finishing."""
    monkeypatch.setenv("FAKE_CLAUDE_ASK", ASK)
    office = make_office(tmp_path)
    office.heard = notices(office)
    office.start_task("write notes.txt: hi")
    office.wait_idle()
    return office


@pytest.mark.parametrize(
    ("text", "rest", "question", "options"),
    [
        ("All done.", "All done.", None, None),
        ("Here is how:\n```python\nprint(1)\n```", "Here is how:\n```python\nprint(1)\n```", None, None),
        ("Started.\n\n```question\nDark or light?\n- Dark\n- Light: easy to print\n```", "Started.",
         "Dark or light?", [("Dark", ""), ("Light", "easy to print")]),
        # the ways a model bends the format
        ("```question\r\n**Dark or light?**\r\n1. **Dark** — easy on the eyes\r\n2) Light - easy to print\r\n```", "",
         "Dark or light?", [("Dark", "easy on the eyes"), ("Light", "easy to print")]),
        ("Started.\n```question\nWhich name?\n* A-one\n• http://b.example: the short one", "Started.",
         "Which name?", [("A-one", ""), ("http://b.example", "the short one")]),
        ("```question\nWhat is it\ncalled?\n```", "", "What is it called?", []),
        ("```question\n- Only\n- Options\n```", "", None, None),
        ("```question\nFirst?\n- a\n```\nand\n```question\nSecond?\n- b\n```", "and", "Second?", [("b", "")]),
    ],
)
def test_a_question_is_told_from_the_report(text, rest, question, options):
    left, found = split_question(text)
    assert left == rest
    if question is None:
        assert found is None
    else:
        assert found == {"text": question, "options": [{"label": label, "about": about} for label, about in options]}


def test_a_long_list_or_a_long_option_stays_readable():
    many = "".join(f"- option {n}\n" for n in range(20))
    assert len(split_question(f"```question\nWhich?\n{many}```")[1]["options"]) == MAX_OPTIONS
    sentence = "Keep everything in one file that the user can open, read and copy to another computer by hand: simple"
    assert split_question(f"```question\nWhich?\n- {sentence}\n```")[1]["options"] == [{"label": sentence, "about": ""}]


def test_a_question_is_shown_and_the_review_waits(asking):
    question = asking.question
    assert (question["agent"], question["text"]) == ("backend", "Where should the notes live?")
    assert question["options"][0] == {"label": "In a file", "about": "works offline"}
    assert asking.agents["backend"] == {"status": "asking", "bubble": "Where should the notes live?", "skill": None}
    assert asking.snapshot()["question"] == question
    assert asking.desks["backend"].reply == "The start is there."  # the block itself is not part of the report
    assert [entry["kind"] for entry in asking._log if entry["agent"] == "backend"][-2:] == ["result", "question"]
    assert [(kind, agent) for kind, agent, _ in asking.heard] == [("question", "backend")]

    with pytest.raises(ValueError, match="backren"):
        asking.request_review()


def test_the_answer_goes_on_in_the_same_conversation(asking, fake_claude):
    asking.answer(asking.question["id"], " In a file ")
    assert asking.question is None
    asking.wait_idle()

    call = fake_claude()[-1]
    assert call["args"][call["args"].index("--resume") + 1] == "sess-1"
    assert "Where should the notes live?" in call["prompt"] and "Ответ: In a file\n" in call["prompt"]
    assert asking.agents["backend"]["status"] == "idle" and asking.task == "write notes.txt: hi"
    assert asking.heard[-1][:2] == ("done", "backend")


def test_the_user_can_leave_the_choice_to_the_developer(asking, fake_claude):
    asking.answer(asking.question["id"], "")
    asking.wait_idle()

    assert "На твоё усмотрение" in fake_claude()[-1]["prompt"]
    assert asking.question is None


def test_only_the_open_question_can_be_answered(asking, fake_claude):
    for wrong in (None, "", "0000", 5):
        with pytest.raises(ValueError, match="уже закрыт"):
            asking.answer(wrong, "yes")
    question = asking.question["id"]
    asking.answer(question, "In a file")
    asking.wait_idle()
    calls = len(fake_claude())
    with pytest.raises(ValueError, match="уже закрыт"):
        asking.answer(question, "In a file")  # a second click
    assert len(fake_claude()) == calls


def test_a_question_is_still_there_after_a_restart(asking, fake_claude, tmp_path):
    asking.close()
    again = make_office(tmp_path)
    assert again.question["text"] == "Where should the notes live?"
    assert again.agents["backend"]["status"] == "asking"
    assert "Where should the notes live?" in (again.workspace / SUMMARY_FILE).read_text(encoding="utf-8")

    again.answer(again.question["id"], "In a file")
    again.wait_idle()

    # A fresh conversation hears the task along with the answer.
    call = fake_claude()[-1]
    assert "--resume" not in call["args"]
    assert "write notes.txt: hi" in call["prompt"] and "In a file" in call["prompt"]


@pytest.mark.parametrize("way", ["a new task", "accept", "throw away"])
def test_a_question_goes_when_the_work_takes_another_way(asking, way):
    if way == "a new task":
        asking.start_task("write other.txt: x\nWhere should the notes live?")
    elif way == "accept":
        asking.accept()
    else:
        asking.throw_away()
    asking.wait_idle()

    assert asking.question is None and asking.agents["backend"]["status"] == "idle"
    if way == "throw away":
        asking.bring_back()
        assert asking.question["text"] == "Where should the notes live?"
        assert asking.agents["backend"]["status"] == "asking"


def test_developers_may_ask_unless_the_autopilot_is_on(fake_claude, tmp_path):
    office = make_office(tmp_path)
    office.start_task("write a.txt: a")
    office.wait_idle()
    assert "```question" in fake_claude()[-1]["prompt"]
    office.accept()

    office.set_autopilot(True)
    office.start_task("write b.txt: b")
    office.wait_idle(30)
    built = [call["prompt"] for call in fake_claude() if "write b.txt: b" in call["prompt"] and "--json-schema" not in call["args"]]
    assert built and all("```question" not in prompt and "ничего не спрашивай" in prompt for prompt in built)


def test_a_question_asked_all_the_same_holds_the_autopilot_and_the_queue(fake_claude, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE_ASK", ASK)
    office = make_office(tmp_path)
    office.set_autopilot(True)
    office.add_to_queue("write a.txt: a")
    office.add_to_queue("write b.txt: Where should the notes live?")
    office.wait_idle(30)
    assert office.question and office.verdict is None and titles(office) == ["write b.txt: Where should the notes live?"]

    office.answer(office.question["id"], "In a file")
    office.wait_idle(60)

    assert [done["title"] for done in office.history] == ["write a.txt: a"]
    assert office.task_title.startswith("write b.txt") and office.verdict["approved"]


def test_a_style_search_gives_the_question_back(fake_claude, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE_ASK", "Which look?\n- Calm\n- Loud")
    office = make_office(tmp_path)
    office.start_task("write a.txt: a", "frontend")
    office.wait_idle()

    office.propose_styles("a timer")
    office.wait_idle()
    assert office.agents["frontend"] == {"status": "asking", "bubble": "Which look?", "skill": None}
    office.choose_style(0)
    assert office.agents["frontend"]["bubble"] == "Which look?"


def test_a_saved_question_is_checked(asking, tmp_path):
    asking.close()
    state = asking.workspace / STATE_FILE
    saved = json.loads(state.read_text(encoding="utf-8"))
    for broken in ("text", {**saved["question"], "agent": "reviewer"}, {**saved["question"], "options": ["In a file"]},
                   {**saved["question"], "text": ""}):
        state.write_text(json.dumps({**saved, "question": broken}), encoding="utf-8")
        again = Office(asking.workspace)
        assert again.question is None and again.agents["backend"]["status"] == "idle"
        assert again.task == "write notes.txt: hi"


def test_a_question_over_http(fake_claude, server, monkeypatch):  # noqa: F811
    monkeypatch.setenv("FAKE_CLAUDE_ASK", ASK)
    url, office = server
    post(url, "/api/task", {"text": "write notes.txt: hi"})
    office.wait_idle()
    question = json.loads(request(url + "/api/state")[1])["question"]

    assert post(url, "/api/answer", {"id": "nope", "text": "x"})[0] == 400
    assert post(url, "/api/answer", {"text": "x"})[0] == 400
    status, state = post(url, "/api/answer", {"id": question["id"], "text": "In a file"})
    assert status == 200 and state["question"] is None
    office.wait_idle()
    assert "In a file" in fake_claude()[-1]["prompt"]
