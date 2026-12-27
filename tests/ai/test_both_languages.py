import json

import pytest

from app.ai.both_languages import ask_in_both_languages
from app.ai.client import AiError
from tests.ai.test_ask import FakeAi

ENGLISH, URDU = "Why was the launch late?", "Launch late kyun hua?"


def answer(english: str = ENGLISH, roman_urdu: str = URDU) -> str:
    return json.dumps({"english": english, "roman_urdu": roman_urdu})


@pytest.mark.parametrize(
    ("question", "asked"),
    [
        ("Launch late kyun hua tha?", ["Launch late kyun hua tha?", ENGLISH]),
        ("Why was it late?", ["Why was it late?", URDU]),
        ("Launch late?", ["Launch late?", ENGLISH, URDU]),
    ],
    ids=["Roman Urdu", "English", "too short to see"],
)
async def test_my_own_words_stay_and_the_other_language_is_added(
    question: str, asked: list[str]
) -> None:
    ai = FakeAi(answer())

    assert await ask_in_both_languages(ai, question) == asked
    assert ai.sent["content"] == f"<question>\n{question}\n</question>"
    assert question not in ai.sent["instructions"]


async def test_the_same_or_an_empty_text_is_not_searched_twice() -> None:
    assert await ask_in_both_languages(FakeAi(answer("BRIN?", " ")), "BRIN?") == ["BRIN?"]


async def test_the_wrong_shape_is_an_error() -> None:
    with pytest.raises(AiError):
        await ask_in_both_languages(FakeAi("Late packaging"), URDU)
