import pytest

from app.ai.language import Language, find_language
from evals.notes import EvalNote, load_notes


@pytest.mark.parametrize("note", load_notes(), ids=lambda note: note.id)
def test_the_test_notes(note: EvalNote) -> None:
    english = note.group in ("en", "trick")

    assert find_language(note.text) == (Language.ENGLISH if english else Language.ROMAN_URDU)


@pytest.mark.parametrize("note", load_notes(), ids=lambda note: note.id)
def test_the_test_questions(note: EvalNote) -> None:
    """Written by hand: which questions in notes.md are in Roman Urdu."""
    urdu = note.group == "ru" or note.id in ("mix-2", "mix-3")

    assert find_language(note.question) == (Language.ROMAN_URDU if urdu else Language.ENGLISH)


@pytest.mark.parametrize(
    ("text", "language"),
    [
        ("Doodh lana hai", Language.ROMAN_URDU),
        ("Kal Ali ko call karna hai, office ke baad", Language.ROMAN_URDU),
        ("Call the bank and ask about my card", Language.ENGLISH),
        ("Lunch with Ali at the Hai Hai cafe, then the bank, then home with the cake and the "
         "flowers that my sister wants for the party. They close at five, so be there early. "
         "Bring the blue bag and the card from the shop, but not the old one", Language.ENGLISH),
        ("Buy milk", Language.UNKNOWN),
        ("کل علی کو فون کرنا ہے", Language.UNKNOWN),
        ("Mein Auto ist kaputt, ich muss es morgen in die Werkstatt bringen", Language.UNKNOWN),
        ("No se puede pagar hasta el lunes, hay que llamar al banco", Language.UNKNOWN),
        ("Je ne sais pas si le train part demain, il se peut que non", Language.UNKNOWN),
        ("", Language.UNKNOWN),
    ],
)  # fmt: skip
def test_other_notes(text: str, language: Language) -> None:
    assert find_language(text) == language
