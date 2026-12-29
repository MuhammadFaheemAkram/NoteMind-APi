from pathlib import Path

import pytest

from evals import mark_ask
from evals.ask_answers import TO_MARK, AskAnswer, AskRun, load, save
from evals.ask_questions import AskFlag, AskQuestion, check_ask_answer, load_ask_questions
from evals.notes import load_notes

SOURCES = ["mine > a", "mine > b"]
BP = AskQuestion(1, "Mera BP kitna tha?", "Mine", answer="138", one_of=["mine > a"])
PULSE = AskQuestion(4, "And my pulse?", "", answer="70", one_of=["mine > a"], old="138")
NOWHERE = AskQuestion(2, "What is my shoe size?", "Not in the notes")


def test_my_questions_can_be_read() -> None:
    questions = load_ask_questions()
    named = {name for q in questions for name in (*q.one_of, *q.all_of, q.near) if name}
    mine = {f"mine > {note.id}" for note in load_notes()}

    assert [question.number for question in questions] == list(range(1, 38))
    assert sum(question.answer is None for question in questions) == 8
    assert sum(question.before is not None for question in questions) == 11
    assert {name for name in named if name.startswith("mine > ")} <= mine


def test_i_mark_some_of_each_group() -> None:
    questions = load_ask_questions()

    assert len(set(TO_MARK)) == 15
    first = [question for question in questions if not question.is_extra]
    assert {q.group for q in first if q.number in TO_MARK} == {q.group for q in first}


@pytest.mark.parametrize(
    ("lines", "problem"),
    [
        ("- note: a > b", "both an answer"),
        ("- answer: 138", "both an answer"),
        ("- before: Kya?", "both before"),
        ("- anwser: 138", "Can't read"),
    ],
)
def test_a_mistake_in_the_file_is_an_error(tmp_path: Path, lines: str, problem: str) -> None:
    file = tmp_path / "questions.md"
    file.write_text(f"# Title\n\nnot read\n\n## Group\n\n1. What?\n   {lines}\n")

    with pytest.raises(ValueError, match=problem):
        load_ask_questions(file)


def test_when_the_search_has_found_enough() -> None:
    question = AskQuestion(1, "?", "", answer="x", one_of=["a", "b"], all_of=["c"])

    assert question.is_found_in(["c", "b"])
    assert not question.is_found_in(["a", "b"])
    assert not question.is_found_in(["c"])


@pytest.mark.parametrize(
    ("question", "answer", "flags"),
    [
        (BP, "Aap ka BP 138 tha [1].", []),
        (BP, "138 [1][2]", []),
        (BP, "Aap ka BP 138 tha.", [AskFlag.NO_SOURCE]),
        (BP, "Aap ka BP 138 tha [2].", [AskFlag.WRONG_SOURCE]),
        (BP, "Aap ka BP 138 tha [1][3].", [AskFlag.UNKNOWN_SOURCE]),
        (BP, "The notes do not say what it was [1].", [AskFlag.LANGUAGE]),
        (BP, "- **138** [1]", [AskFlag.FORMAT]),
        (AskQuestion(3, "BP?", "", answer="138", one_of=["mine > a"]), "It was 138 [1].", []),
        (PULSE, "It was 70 [1].", []),
        (PULSE, "Your BP was 138, and your pulse was 70 [1].", [AskFlag.OLD_ANSWER]),
        (NOWHERE, "The notes do not say it.", []),
        (NOWHERE, "Your shoe size is 42 [2].", [AskFlag.SOURCE_WITHOUT_ANSWER]),
    ],
)
def test_flags(question: AskQuestion, answer: str, flags: list[AskFlag]) -> None:
    assert check_ask_answer(question, SOURCES, answer) == flags


def test_marking_can_stop_and_go_on(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    file = tmp_path / "run.json"
    answers = [AskAnswer(q.number, "The AI", SOURCES, None, []) for q in load_ask_questions()]
    save(AskRun("model", "2026-12-27", "first", "0.01", answers), file)
    monkeypatch.setattr(mark_ask, "load", lambda: load(file))
    monkeypatch.setattr(mark_ask, "save", lambda run: save(run, file))
    typed = iter(["y", "what", "n", "q", "s", *["y"] * 12])
    monkeypatch.setattr("builtins.input", lambda _: next(typed))

    mark_ask.main()
    assert "13 left" in capsys.readouterr().out
    mark_ask.main()

    assert "13 of 14 are right" in capsys.readouterr().out
    assert load(file).unmarked == []
