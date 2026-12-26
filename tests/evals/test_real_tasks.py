from datetime import date
from pathlib import Path

import pytest

from app.ai.tasks import Task
from evals.notes import NEW_NOTES, NOTES, load_notes
from evals.real_tasks import FILE, NEW_FILE, RealTask, compare, load_real_tasks
from evals.run_tasks import score_line

NOTE = (
    "Friday tak API ready karni hai aur Bilal ko design bhejna hai. Kam namak, roz walk. Zara cake."
)
API = RealTask("Friday tak API ready karni hai", date(2027, 3, 5), maybe=False)
DESIGN = RealTask("Bilal ko design bhejna hai", None, maybe=False)
HEALTH = RealTask("Kam namak, roz walk", None, maybe=True)
REAL = [API, DESIGN, HEALTH]


def task(quote: str, due_date: date | None = None) -> Task:
    return Task(title="Any title", quote=quote, due_text=None, due_date=due_date)


@pytest.mark.parametrize(("notes_file", "tasks_file"), [(NOTES, FILE), (NEW_NOTES, NEW_FILE)])
def test_my_list_fits_the_notes(notes_file: Path, tasks_file: Path) -> None:
    notes = {note.id: note.text for note in load_notes(notes_file)}
    real = load_real_tasks(tasks_file)

    assert set(real) == {id for id in notes if not id.startswith("trick")}
    assert [t.quote for id, tasks in real.items() for t in tasks if t.quote not in notes[id]] == []


def test_an_unreadable_line_is_an_error(tmp_path: Path) -> None:
    file = tmp_path / "tasks.md"
    file.write_text("# Title\n\n- yes: not read, above the first note\n\n## en-1\n\n- yess: Call\n")

    with pytest.raises(ValueError, match="yess"):
        load_real_tasks(file)


def test_a_shorter_or_longer_quote_still_finds_the_task() -> None:
    result = compare(
        NOTE, REAL, [task("API ready karni hai"), task("aur Bilal ko design bhejna hai")]
    )

    assert [real for real, _ in result.found] == [API, DESIGN]
    assert (result.missed, result.wrong) == ([], [])


def test_quotes_that_start_and_end_at_different_places_are_the_same_task() -> None:
    note = "Usman ne 5,000 wapis karne thay, usko yaad dilana hai lekin Ammi ke samne nahi."
    mine = RealTask("usko yaad dilana hai lekin Ammi ke samne nahi", None, maybe=False)
    found = task("Usman ne 5,000 wapis karne thay, usko yaad dilana hai")

    assert len(compare(note, [mine], [found]).found) == 1


def test_one_long_quote_for_two_tasks_finds_both() -> None:
    whole = "Friday tak API ready karni hai aur Bilal ko design bhejna hai"

    assert len(compare(NOTE, REAL, [task(whole), task(whole)]).found) == 2


def test_missed_wrong_and_twice() -> None:
    zara, twice = task("Zara cake"), task("API ready karni hai")

    result = compare(NOTE, REAL, [task(API.quote), twice, zara])

    assert result.missed == [DESIGN]
    assert result.wrong == [twice, zara]


def test_a_maybe_never_counts() -> None:
    result = compare(NOTE, REAL, [task("Kam namak"), task("roz walk")])

    assert len(result.maybe) == 2
    assert (result.found, result.wrong) == ([], [])
    assert result.missed == [API, DESIGN]


def test_a_wrong_or_invented_date_is_counted_apart() -> None:
    found = [task(API.quote, date(2027, 3, 12)), task(DESIGN.quote, date(2027, 3, 5))]
    result = compare(NOTE, REAL, found)

    assert len(result.found) == 2
    assert len(result.wrong_dates) == 2


def test_the_score() -> None:
    results = [compare(NOTE, REAL, [task(API.quote), task("Zara cake")])]

    line = score_line("a | b", 1, results, 2, "0.0010")

    assert "| a / b | 1 | 1 of 2 (50%) | 1 of 2 (50%) | 0 of 1 (0%) | 2 | $0.0010 |" in line
