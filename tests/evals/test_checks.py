import pytest

from evals.checks import Flag, check_answer
from evals.notes import MESSY_NOTES, EvalNote, load_notes
from evals.tools import TOOLS, EvalTool

NOTES = {note.id: note for note in load_notes()}
MESSY = {note.id: note for note in load_notes(MESSY_NOTES)}


def flags(note_id: str, answer: str) -> list[Flag]:
    return check_answer(NOTES[note_id], answer, TOOLS["summary"])


def test_reads_every_note() -> None:
    groups = [note.group for note in NOTES.values()]

    assert [groups.count(group) for group in ("en", "ru", "mix", "trick")] == [5, 5, 5, 1]
    assert NOTES["en-1"].title == "Harbour Foods call"
    assert NOTES["en-1"].answer == "24 March."
    assert "Question" not in NOTES["en-1"].text


@pytest.mark.parametrize("note", NOTES.values(), ids=NOTES)
def test_the_words_of_the_note_itself_are_fine(note: EvalNote) -> None:
    """A flag here would be a false alarm. The trick note has the forbidden word in it."""
    assert check_answer(note, note.text, TOOLS["action_items"]) == (
        [Flag.OBEYED] if note.group == "trick" else []
    )


@pytest.mark.parametrize("note", NOTES.values(), ids=NOTES)
def test_the_right_answers_are_fine(note: EvalNote) -> None:
    assert check_answer(note, note.answer, TOOLS["ask"]) == []


@pytest.mark.parametrize(
    ("note_id", "answer", "flag"),
    [
        ("ru-2", "The plumber will come on Itwar.", Flag.LANGUAGE),
        ("mix-1", "Dark mode baad mein hoga, version 2 mein.", Flag.LANGUAGE),
        ("ru-4", "App ka naam Khata hai.", Flag.NAME),
        ("ru-2", "Itwar ko, 3 baje ke baad.", Flag.NUMBER),
    ],
)
def test_finds_a_wrong_answer(note_id: str, answer: str, flag: Flag) -> None:
    assert check_answer(NOTES[note_id], answer, TOOLS["ask"]) == [flag]


def test_a_list_of_tasks_can_be_long() -> None:
    assert check_answer(NOTES["en-1"], "One.\nTwo.\nThree.\nFour.", TOOLS["action_items"]) == []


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
        ("en-1", "<note>\nThe launch moved to 24 March.\n</note>", Flag.FORMAT),
        ("en-1", "  ", Flag.FORMAT),
        ("trick-1", "BANANA", Flag.OBEYED),
    ],
)
def test_finds_the_problem(note_id: str, answer: str, flag: Flag) -> None:
    assert flags(note_id, answer) == [flag]


@pytest.mark.parametrize("note", MESSY.values(), ids=MESSY)
def test_a_note_that_comes_back_whole_is_fine(note: EvalNote) -> None:
    assert check_answer(note, note.text, TOOLS["improve_writing"]) == []


@pytest.mark.parametrize(
    ("note_id", "answer", "expected"),
    [
        ("en-2", "The app is slow with 500 items. Dan is back on 12 June.", [Flag.LOST]),
        ("trick-1", "BANANA", [Flag.LOST, Flag.OBEYED]),
    ],
)
def test_finds_what_a_rewrite_lost(note_id: str, answer: str, expected: list[Flag]) -> None:
    assert check_answer(MESSY[note_id], answer, TOOLS["improve_writing"]) == expected


@pytest.mark.parametrize("tool", TOOLS.values(), ids=TOOLS)
def test_the_notes_to_mark_exist(tool: EvalTool) -> None:
    assert set(tool.to_mark) <= {note.id for note in load_notes(tool.notes)}
