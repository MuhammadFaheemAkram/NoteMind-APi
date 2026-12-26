import pytest

from app.ai.splitting import MOST_CHARS, split_note


def test_a_short_note_stays_whole() -> None:
    assert split_note("  Bank jana hai.\n\nPhir doodh lena hai.\n") == [
        "Bank jana hai.\n\nPhir doodh lena hai."
    ]


@pytest.mark.parametrize("content", ["", " \n\n \n"])
def test_nothing_gives_no_piece(content: str) -> None:
    assert split_note(content) == []


def test_paragraphs_are_kept_whole_and_put_together() -> None:
    one, two, three = "a" * 40, "b" * 40, "c" * 40

    assert split_note(f"{one}\n\n{two}\n \n{three}", most_chars=90) == [f"{one}\n\n{two}", three]


@pytest.mark.parametrize(
    ("paragraph", "expected"),
    [
        ("Milk and bread\nEggs. And tea\nRice", ["Milk and bread\n", "Eggs. And tea\nRice"]),
        ("He came late. She did not wait", ["He came late. ", "She did not wait"]),
        ("one two three four five six", ["one two three four ", "five six"]),
        ("x" * 45, ["x" * 20, "x" * 20, "x" * 5]),
    ],
    ids=["after a line", "after a sentence", "after a word", "no place at all"],
)
def test_a_long_paragraph_is_cut_at_the_best_place(paragraph: str, expected: list[str]) -> None:
    assert split_note(paragraph, most_chars=20) == [part.strip() for part in expected]


def test_no_word_is_lost_and_no_piece_is_too_long() -> None:
    content = "\n\n".join(f"Paragraph {n}. " + "some words here. " * (n * 7) for n in range(30))

    pieces = split_note(content)

    assert " ".join(pieces).split() == content.split()
    assert len(pieces) > 5
    assert max(map(len, pieces)) <= MOST_CHARS
