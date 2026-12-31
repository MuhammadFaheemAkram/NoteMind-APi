import json
from decimal import Decimal

import httpx2
import pytest
from google import genai
from google.genai import types

from app.ai.client import AiCall, AiError, AiProblem, CallEnd
from app.ai.embeddings import DIMENSIONS, MODEL, GeminiEmbedder, Piece
from app.ai.gemini_keys import GeminiKeys
from tests.ai.fake_gemini import Handler


def connect(handler: Handler, calls: list[AiCall]) -> GeminiEmbedder:
    options = types.HttpOptions(
        retry_options=types.HttpRetryOptions(attempts=1),
        httpx_async_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler)),
    )
    return GeminiEmbedder(
        GeminiKeys([genai.Client(api_key="test-key", http_options=options)]), record=calls.append
    )


def answer(request: httpx2.Request) -> httpx2.Response:
    """Each embedding starts with the number of its text, so a mix-up is visible."""
    texts = json.loads(request.content)["requests"]
    embeddings = [{"values": [float(i)] * DIMENSIONS} for i, _ in enumerate(texts)]
    usage = {"promptTokenCount": 1000}
    return httpx2.Response(200, json={"embeddings": embeddings, "usageMetadata": usage})


def sent_texts(request: httpx2.Request) -> list[str]:
    return [one["content"]["parts"][0]["text"] for one in json.loads(request.content)["requests"]]


async def test_one_embedding_for_each_piece_with_its_title() -> None:
    calls: list[AiCall] = []
    sent: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(request)
        return answer(request)

    embedder = connect(handler, calls)
    embeddings = await embedder.embed_pieces([Piece("Gaari", "Service"), Piece("", "Milk")])

    assert [embedding[0] for embedding in embeddings] == [0.0, 1.0]
    assert sent_texts(sent[0]) == ["title: Gaari | text: Service", "title: none | text: Milk"]
    body = json.loads(sent[0].content)["requests"][0]
    assert body["outputDimensionality"] == DIMENSIONS
    [call] = calls
    assert (call.purpose, call.model, call.end) == ("index", MODEL, CallEnd.DONE)
    assert call.cost_usd == Decimal("0.0002")


async def test_a_question_has_its_own_format() -> None:
    sent: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(request)
        return answer(request)

    assert len(await connect(handler, []).embed_question("Gaari kab?")) == DIMENSIONS
    assert sent_texts(sent[0]) == ["task: search result | query: Gaari kab?"]


async def test_many_pieces_go_in_several_calls() -> None:
    calls: list[AiCall] = []

    embeddings = await connect(answer, calls).embed_pieces([Piece("", "x")] * 101)

    assert (len(embeddings), len(calls)) == (101, 3)


async def test_nothing_to_embed_makes_no_call() -> None:
    calls: list[AiCall] = []

    assert await connect(answer, calls).embed_pieces([]) == []
    assert calls == []


@pytest.mark.parametrize(
    ("response", "problem"),
    [
        (httpx2.Response(429, headers={"retry-after": "7"}, json={"error": {}}), AiProblem.BUSY),
        (httpx2.Response(404, json={"error": {}}), AiProblem.REFUSED),
        (httpx2.Response(503, json={"error": {}}), AiProblem.UNAVAILABLE),
        (httpx2.Response(200, json={"embeddings": []}), AiProblem.BAD_ANSWER),
        (httpx2.Response(200, json={"embeddings": [{"values": [1.0]}]}), AiProblem.BAD_ANSWER),
    ],
    ids=["busy", "unknown model", "down", "too few", "too short"],
)
async def test_failures(response: httpx2.Response, problem: AiProblem) -> None:
    calls: list[AiCall] = []

    with pytest.raises(AiError) as error:
        await connect(lambda _: response, calls).embed_question("My private question")

    assert error.value.problem == problem
    assert "private" not in str(error.value)
    assert error.value.retry_after_seconds == (7 if problem == AiProblem.BUSY else None)
    assert [call.end for call in calls] == [CallEnd.FAILED]


async def test_no_connection() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("no route", request=request)

    with pytest.raises(AiError) as error:
        await connect(handler, []).embed_question("x")

    assert error.value.problem == AiProblem.UNAVAILABLE
