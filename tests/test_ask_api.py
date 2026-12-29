import json
from collections.abc import Iterator
from decimal import Decimal

import httpx2
import pytest
from httpx2 import AsyncClient, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.full_question import Turn
from app.core.database import SessionLocal
from app.main import app
from app.models.note import ACCOUNT
from app.services import ask_service
from app.services.ask_service import AskService
from app.services.daily_budget import DailyBudget
from app.services.search_service import SearchService
from tests.ai.fake_gemini import ERROR, Events, completed, connect, delta
from tests.ai.test_ask import FakeAi
from tests.test_indexer import FakeEmbedder, add_note, make_indexer
from tests.test_search_api import write
from tests.test_stream_api import read_events

URL = "/api/v1/ask"


@pytest.fixture(autouse=True)
def clean_state() -> Iterator[None]:
    app.state.budget = DailyBudget(Decimal(1))
    app.state.embedder = FakeEmbedder()
    yield
    app.state.ai = app.state.embedder = None


def use_gemini(*events: dict) -> list[httpx2.Request]:
    sent: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(request)
        return Events(*events).response()

    app.state.ai = connect(handler, lambda call: app.state.budget.add(call))
    return sent


async def ask(client: AsyncClient, auth: dict[str, str], question: str = "Cake kab?") -> Response:
    return await client.post(URL, headers=auth, json={"question": question}, timeout=5)


async def test_the_sources_come_first_and_then_the_answer(
    client: AsyncClient, auth: dict[str, str], db: AsyncSession
) -> None:
    await write(db, "Kal cake order karna hai")
    await make_indexer(FakeEmbedder()).index_all()
    sent = use_gemini(delta("Kal "), delta("[1]."), completed())

    response = await ask(client, auth)

    assert response.status_code == 200
    source = {
        "n": 1,
        "local_id": "id-1",
        "title": "Zara",
        "snippet": "Kal cake order karna hai",
        "project": None,
    }
    *events, done = read_events(response.text)
    assert events == [{"sources": [source]}, {"delta": "Kal "}, {"delta": "[1]."}]
    assert done["done"] is True
    assert "Kal cake order karna hai" in sent[-1].content.decode()


async def test_only_five_notes_and_no_long_ones_go_to_the_ai(
    client: AsyncClient, auth: dict[str, str], db: AsyncSession
) -> None:
    app.state.embedder = None  # by words, a note comes whole
    for i in range(7):
        await write(db, "cake " * 2_000, local_id=f"n{i}")
    sent = use_gemini(delta("Kal"), completed())

    response = await ask(client, auth)

    assert len(read_events(response.text)[0]["sources"]) == 5
    assert len(json.dumps(json.loads(sent[-1].content)["input"])) < 5 * 1_600


async def test_a_failure_is_the_last_event(
    client: AsyncClient, auth: dict[str, str], db: AsyncSession
) -> None:
    use_gemini(delta("Kal"), ERROR)

    events = read_events((await ask(client, auth)).text)

    assert events == [{"sources": []}, {"delta": "Kal"}, {"error": "AI_UNAVAILABLE"}]


async def test_the_database_is_free_while_the_answer_comes(db: AsyncSession) -> None:
    async with SessionLocal() as session:
        search = SearchService(session, FakeEmbedder(), DailyBudget(Decimal(1)))
        events = await AskService(session, search, FakeAi()).ask("Cake kab?", [ACCOUNT])

        assert not session.in_transaction()
        assert [event async for event in events][-1]["done"] is True


async def test_without_an_ai_or_a_token(client: AsyncClient, auth: dict[str, str]) -> None:
    no_ai = await ask(client, auth)
    assert (no_ai.status_code, no_ai.json()["code"]) == (503, "AI_UNAVAILABLE")
    assert (await ask(client, {})).status_code == 401


async def test_wrong_input(client: AsyncClient, auth: dict[str, str]) -> None:
    use_gemini()

    assert (await ask(client, auth, " ")).status_code == 422
    assert (await ask(client, auth, "x" * 501)).status_code == 422


async def test_a_follow_up_reaches_the_ai_with_the_conversation(
    client: AsyncClient, auth: dict[str, str], db: AsyncSession
) -> None:
    both = '{"english": "How much is the cake online?", "roman_urdu": "Cake online kitne ka hai?"}'
    sent = use_gemini(delta(both), completed())
    history = [{"question": "Cake kitne ka hai?", "answer": "2,000 ka."}]
    body = {"question": "Aur online?", "history": history}

    response = await client.post(URL, headers=auth, json=body)

    assert response.status_code == 200
    first, second = (json.loads(request.content)["input"] for request in sent)
    assert "Cake kitne ka hai?" in json.dumps(first)
    assert "Cake online kitne ka hai?" in json.dumps(second)
    too_long = await client.post(URL, headers=auth, json={**body, "history": history * 4})
    assert too_long.status_code == 422


async def test_a_follow_up_that_is_not_complete_goes_along_with_the_conversation(
    client: AsyncClient, auth: dict[str, str], db: AsyncSession
) -> None:
    sent = use_gemini(delta("no json"), completed())
    history = [{"question": "Cake kitne ka hai?", "answer": "2,000 ka [1]."}]

    await client.post(URL, headers=auth, json={"question": "Aur online?", "history": history})

    answering = json.loads(sent[-1].content)["input"]
    assert "Question: Cake kitne ka hai?\nAnswer: 2,000 ka.\n</conversation>" in answering
    assert "<question>\nAur online?\n</question>" in answering


async def test_when_the_first_call_hangs_a_second_one_makes_the_question_complete(
    db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ask_service, "SECOND_TRY", 0.01)
    both = '{"english": "How much is it online?", "roman_urdu": "Online kitne ka hai?"}'
    answers = [Events(hang=True), Events(delta(both), completed())]
    ai = connect(lambda _: answers.pop(0).response(), lambda _: None)
    search = SearchService(db, FakeEmbedder(), DailyBudget(Decimal(1)))

    full = await AskService(db, search, ai).complete("Aur online?", [Turn("Cake?", "2,000")])

    assert (full.text, answers) == ("Online kitne ka hai?", [])


async def test_a_question_that_means_nothing_alone_still_finds_the_note_of_the_old_one(
    db: AsyncSession,
) -> None:
    for local_id, text in (("milk", "Doodh"), ("car", "Gaari"), ("cake", "Cake")):
        await add_note(db, local_id, text)
    await make_indexer(FakeEmbedder()).index_all()
    search = SearchService(db, FakeEmbedder(), DailyBudget(Decimal(1)))
    service = AskService(db, search, FakeAi("no json"))

    full = await service.complete("Online?", [Turn("Cake?", "Kal.")])
    hits = await service.find(full, ["phone"])

    assert [hit.note.local_id for hit in hits][:2] == ["milk", "cake"]


async def test_when_the_first_step_fails_it_still_answers(db: AsyncSession) -> None:
    search = SearchService(db, FakeEmbedder(), DailyBudget(Decimal(1)))

    full = await AskService(db, search, FakeAi("no json")).complete("Cake kab?")

    assert full.searches == ["Cake kab?"]
