import json

import pytest

from app.ai.client import AiError, AiProblem
from app.ai.language import Language
from app.ai.tidy_note import MIXED, TidyNote, find_spoken_language, tidy_up
from tests.ai.test_tasks import FakeAi

SPOKEN = "عمر نے table {order} کیا ہے"


def answer(*paragraphs: list[str], title: str = "x") -> str:
    """What the model writes. The language of a sentence never reaches the app."""
    sentences = [[{"language": "both", "text": text} for text in one] for one in paragraphs]
    return json.dumps({"paragraphs": sentences, "title": title})


async def test_gives_a_title_and_a_text() -> None:
    ai = FakeAi(answer(["Omar ne table order kiya hai.\n"], title=" Naya\n table "))

    note = await tidy_up(ai, SPOKEN)

    assert note == TidyNote(title="Naya table", text="Omar ne table order kiya hai.")
    assert ai.sent["content"] == f"<spoken>\n{SPOKEN}\n</spoken>"
    assert f"Write in {MIXED}." in ai.sent["instructions"]


async def test_joins_the_sentences_and_keeps_the_paragraphs() -> None:
    ai = FakeAi(
        answer(["The price is the same.", " ", "Client khush hai."], [], ["Bank jana hai."])
    )

    note = await tidy_up(ai, SPOKEN)

    assert note.text == "The price is the same. Client khush hai.\n\nBank jana hai."


async def test_the_language_comes_before_each_text_and_the_title_last() -> None:
    """The order is what keeps a mixed note mixed: see evals/TIDY_SCORES.md."""
    ai = FakeAi(answer(["y"]))
    await tidy_up(ai, SPOKEN)

    schema = ai.sent["json_schema"]
    assert list(schema["properties"]) == ["paragraphs", "title"]
    assert list(schema["$defs"]["Sentence"]["properties"]) == ["language", "text"]


@pytest.mark.parametrize("wrong", ["", '{"title": "x"}', answer(), answer([" "]), "Hello!"])
async def test_a_wrong_answer_is_an_error_without_the_words(wrong: str) -> None:
    with pytest.raises(AiError) as caught:
        await tidy_up(FakeAi(wrong), SPOKEN)

    assert caught.value.problem == AiProblem.BAD_ANSWER
    assert "Hello" not in str(caught.value)


async def test_a_long_recording_gets_a_long_answer() -> None:
    ai = FakeAi(answer(["y"]))
    await tidy_up(ai, "a" * 5_000)
    assert ai.sent["max_output_tokens"] == 5_000


@pytest.mark.parametrize(
    ("spoken", "language"),
    [
        ("بجلی کا بل آیا ہے", MIXED),
        ("उसको advance चाहिए", MIXED),
        ("Usko advance chahiye aur invoice bhi", MIXED),
        ("The flight is on 14 April and it leaves at 6:40", Language.ENGLISH),
        ("Café, 120 €", Language.UNKNOWN),
    ],
)
def test_finds_the_language_in_any_letters(spoken: str, language: str) -> None:
    assert find_spoken_language(spoken) == language
