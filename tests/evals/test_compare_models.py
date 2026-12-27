import json

import httpx2
import pytest

from app.ai.client import AiCall
from app.ai.embeddings import DIMENSIONS, Piece
from evals.compare_models import OLDER, OlderEmbedder, closeness, closest_notes, places_for
from evals.search_questions import SearchQuestion
from tests.ai.test_embeddings import answer, connect
from tests.test_indexer import FakeEmbedder


async def test_the_older_model_gets_the_task_as_a_setting() -> None:
    calls: list[AiCall] = []
    sent: list[dict[str, object]] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.extend(json.loads(request.content)["requests"])
        return answer(request)

    embedder = OlderEmbedder.like(connect(handler, calls))
    embeddings = await embedder.embed_pieces([Piece("Gaari", "Service"), Piece("", "Milk")])
    await embedder.embed_question("Gaari kab?")

    assert [embedding[0] for embedding in embeddings] == [0.0, 1.0]
    assert [one["taskType"] for one in sent] == ["RETRIEVAL_DOCUMENT"] * 2 + ["RETRIEVAL_QUERY"]
    texts = [one["content"]["parts"][0]["text"] for one in sent]
    assert texts == ["Gaari\nService", "Milk", "Gaari kab?"]
    assert {one["outputDimensionality"] for one in sent} == {DIMENSIONS}
    assert all(OLDER in str(one["model"]) for one in sent)
    assert [(call.model, call.cost_usd is not None) for call in calls] == [(OLDER, True)] * 2


def test_the_length_of_an_embedding_does_not_matter() -> None:
    assert closeness([1.0, 0.0], [5.0, 0.0]) == pytest.approx(1)
    assert closeness([1.0, 0.0], [0.0, 3.0]) == pytest.approx(0)


def test_the_best_piece_decides_the_place_of_a_note() -> None:
    pieces = [("a", Piece("", "1")), ("b", Piece("", "2")), ("a", Piece("", "3"))]
    embeddings = [[0.0, 1.0], [1.0, 1.0], [1.0, 0.0]]

    assert closest_notes([1.0, 0.0], pieces, embeddings) == ["a", "b"]


async def test_one_place_for_each_question() -> None:
    pieces = [("p > car", Piece("", "Gaari ki service")), ("p > cake", Piece("", "Cake order"))]
    questions = [
        SearchQuestion(1, "Gaari kab?", "English", ("p > car",)),
        SearchQuestion(2, "Cake?", "English", ("p > car",)),
    ]

    assert await places_for(FakeEmbedder(), questions, pieces) == [1, 2]
