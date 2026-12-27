from pathlib import Path

import pytest

from evals.notes import load_notes
from evals.run_search import score_lines, show
from evals.search_questions import SearchQuestion, in_top, load_questions, place_of


def test_my_questions_can_be_read() -> None:
    questions = load_questions()
    mine = {f"mine > {note.id}" for note in load_notes()}
    named = {name for question in questions for name in question.right}

    assert [question.number for question in questions] == list(range(1, 31))
    assert {name for name in named if name.startswith("mine > ")} <= mine
    assert len({question.group for question in questions}) == 4


@pytest.mark.parametrize("line", ["- not: devjourney > BRIN", "- note: BRIN", "What is it?"])
def test_an_unreadable_line_is_an_error(tmp_path: Path, line: str) -> None:
    file = tmp_path / "questions.md"
    file.write_text(f"# Title\n\nnot read\n\n## Group\n\n1. What?\n   - note: a > b\n   {line}\n")

    with pytest.raises(ValueError, match="Can't read"):
        load_questions(file)


def test_a_question_needs_a_note(tmp_path: Path) -> None:
    file = tmp_path / "questions.md"
    file.write_text("## Group\n\n1. What?\n2. Why?\n   - note: a > b\n")

    with pytest.raises(ValueError, match=r"\[1\]"):
        load_questions(file)


def test_the_first_right_note_decides_the_place() -> None:
    assert place_of(["a > 1", "a > 2"], ["a > 9", "a > 2", "a > 1"]) == 2
    assert place_of(["a > 1"], ["a > 9"]) is None


def test_only_the_first_five_count() -> None:
    assert in_top([1, 5, 6, None]) == 2
    assert in_top([1, 5, 6, None], 1) == 1


def test_the_score(capsys: pytest.CaptureFixture[str]) -> None:
    questions = [
        SearchQuestion(1, "What?", "Notes, asked in English", ("a > 1",)),
        SearchQuestion(2, "Kya?", "Notes, asked in Roman Urdu", ("a > 2",)),
    ]
    places = {"words": [1, None], "meaning": [6, 2], "both": [1, 2]}

    show(questions, places)
    lines = score_lines("a | b", questions, places)

    assert "    -        2     2   2. Kya?" in capsys.readouterr().out
    assert lines[0].endswith("| a / b | words | 1 of 2 | 1 | 1 of 1 | 0 of 1 |")
    assert lines[1].endswith("| meaning | 1 of 2 | 0 | 0 of 1 | 1 of 1 |")
