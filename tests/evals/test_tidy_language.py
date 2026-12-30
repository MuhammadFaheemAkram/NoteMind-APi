import pytest

from evals.tidy_language import MIXED_TEXTS, language_kept, urdu_part

SPOKEN = (
    "I had a call with the client and they like the design but the launch will be late "
    "lekin wo pay nahi karna chah raha aur budget bhi kam hai"
)


def test_a_note_in_both_languages_is_fine() -> None:
    note = (
        "I had a call with the client. They like the design but the launch will be late. "
        "Lekin wo pay nahi karna chah raha. Budget bhi kam hai."
    )
    assert language_kept(SPOKEN, note) is True


@pytest.mark.parametrize(
    "note",
    [
        "Client ke saath call hui hai. Unko design pasand hai lekin launch late hoga. "
        "Wo pay nahi karna chah raha aur budget bhi kam hai.",
        "I had a call with the client. They like the design but the launch will be late. "
        "They do not want to pay for it and the budget would be small.",
    ],
    ids=["all Urdu", "all English"],
)
def test_a_translated_note_is_found(note: str) -> None:
    assert language_kept(SPOKEN, note) is False


@pytest.mark.parametrize("text", ["ڈیزائن the and with my they this that are", "Bilal, 45,000"])
def test_other_letters_or_few_words_say_nothing(text: str) -> None:
    assert urdu_part(text) is None
    assert language_kept(text, SPOKEN) is None


def test_the_made_up_texts_are_mostly_english_with_some_urdu() -> None:
    assert all(0.1 < (urdu_part(text) or 0) < 0.4 for text in MIXED_TEXTS.values())
