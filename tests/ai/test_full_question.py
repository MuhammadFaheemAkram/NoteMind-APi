import json

import pytest

from app.ai.client import AiError
from app.ai.full_question import Turn, complete_question, without_ai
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

    full = await complete_question(ai, question)

    assert (full.text, full.searches) == (question, asked)
    assert ai.sent["content"] == f"<question>\n{question}\n</question>"
    assert question not in ai.sent["instructions"]


async def test_the_same_text_is_not_searched_twice() -> None:
    full = await complete_question(FakeAi(answer("BRIN?", "BRIN?")), "BRIN?")

    assert full.searches == ["BRIN?"]


@pytest.mark.parametrize(
    ("question", "before", "text"),
    [
        ("Aur pehle kab tha?", "Launch?", URDU),
        ("And when was it before?", "Launch kab hai?", ENGLISH),
        ("Online?", "Launch kab hai?", URDU),
        ("Online?", "When is the launch?", ENGLISH),
    ],
)
async def test_a_follow_up_is_replaced_by_the_full_question(
    question: str, before: str, text: str
) -> None:
    ai = FakeAi(answer())

    full = await complete_question(ai, question, [Turn(before, "24 March.")])

    assert (full.text, full.searches) == (text, [ENGLISH, URDU])
    assert f"Question: {before}\nAnswer: 24 March.\n</conversation>" in ai.sent["content"]
    assert "<conversation>" in ai.sent["instructions"]


@pytest.mark.parametrize("text", ["Late packaging", answer(" ")], ids=["no json", "empty"])
async def test_the_wrong_shape_is_an_error(text: str) -> None:
    with pytest.raises(AiError):
        await complete_question(FakeAi(text), URDU)


def test_without_the_ai_the_question_before_still_helps() -> None:
    assert without_ai("Aur online?").searches == ["Aur online?"]
    full = without_ai("Aur online?", [Turn("Old?", "x"), Turn("Battery kitne ki hai?", "32,000")])
    assert full.searches == ["Aur online?", "Battery kitne ki hai? 32,000 Aur online?"]


def test_without_the_ai_the_old_question_stays_apart_from_the_new_one() -> None:
    history = [Turn("Battery kitne ki hai?", "32,000")]

    full = without_ai("Bijli ka bill?", history)

    assert (full.text, full.history) == ("Bijli ka bill?", history)


async def test_a_complete_question_needs_no_conversation() -> None:
    full = await complete_question(FakeAi(answer()), "Aur online?", [Turn("Battery?", "32,000")])

    assert full.history == ()
