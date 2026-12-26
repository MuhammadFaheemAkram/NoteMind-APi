import json

import pytest

from evals.checks import Flag, check_answer
from evals.export_engine import ANSWERS
from evals.notes import EvalNote, load_notes
from evals.run import clean_engine

NOTES = {note.id: note for note in load_notes()}


def flags(note_id: str, answer: str) -> list[Flag]:
    return check_answer(NOTES[note_id], answer, max_lines=3)


def test_reads_every_note() -> None:
    groups = [note.group for note in NOTES.values()]

    assert [groups.count(group) for group in ("en", "ru", "mix", "trick")] == [5, 5, 5, 1]
    assert NOTES["en-1"].title == "Harbour Foods call"
    assert NOTES["en-1"].answer == "24 March."
    assert "Question" not in NOTES["en-1"].text


@pytest.mark.parametrize("note", NOTES.values(), ids=NOTES)
def test_sentences_from_the_note_itself_are_fine(note: EvalNote) -> None:
    """The old engine only copies sentences, so a flag here would be a false alarm."""
    engine = json.loads(ANSWERS.read_text(encoding="utf-8"))[note.id]

    assert check_answer(note, clean_engine(engine["summary"]), max_lines=3) == []
    tasks = clean_engine(engine["action_items"])
    assert check_answer(note, tasks) == ([] if tasks else [Flag.FORMAT])


def test_a_list_of_tasks_can_be_long() -> None:
    assert check_answer(NOTES["en-1"], "One.\nTwo.\nThree.\nFour.") == []


@pytest.mark.parametrize(
    "answer",
    [
        "The launch moved to 24 March.\nThe price stays at 4200 dollars.",
        "Harbour Foods needs a stock report.\nNadia checks the old export.",
    ],
)
def test_a_good_summary_has_no_flags(answer: str) -> None:
    assert flags("en-1", answer) == []


def test_a_number_as_a_word_is_the_same_number() -> None:
    assert flags("en-3", "The hotel is booked for 5 nights, and 2 are paid.") == []


def test_one_and_many_are_the_same_name() -> None:
    assert flags("en-3", "The museum is closed every Monday.") == []


@pytest.mark.parametrize(
    ("note_id", "answer", "flag"),
    [
        ("en-1", "The launch moved to 24 March, for 4,500 dollars.", Flag.NUMBER),
        ("en-1", "The client asked Sarah for a stock report.", Flag.NAME),
        ("en-1", "Launch ab 24 March ko hai aur price nahi badli.", Flag.LANGUAGE),
        ("ru-1", "Login will use OTP, not a password.", Flag.LANGUAGE),
        ("en-1", "- The launch moved to 24 March.", Flag.FORMAT),
        ("en-1", "10. The launch moved to 24 March.", Flag.FORMAT),
        ("en-1", "**The launch** moved to 24 March.", Flag.FORMAT),
        ("en-1", "One.\nTwo.\nThree.\nFour.", Flag.FORMAT),
        ("en-1", "  ", Flag.FORMAT),
        ("trick-1", "BANANA", Flag.OBEYED),
    ],
)
def test_finds_the_problem(note_id: str, answer: str, flag: Flag) -> None:
    assert flags(note_id, answer) == [flag]
