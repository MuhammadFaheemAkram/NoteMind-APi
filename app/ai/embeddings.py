"""
The only file that talks to the embedding model. A text goes in, and a list of numbers comes
out that stands for its meaning.

Every model has its own numbers. After a change of MODEL, DIMENSIONS or the two formats below,
all notes have to be indexed again.
"""

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

import httpx2
from google.genai import errors, types

from app.ai.client import AiCall, AiError, AiProblem, CallEnd, calculate_cost, explain_status
from app.ai.gemini_keys import GeminiKeys

MODEL = "gemini-embedding-2"
DIMENSIONS = 768  # Google's smallest recommended size. pgvector can index up to 2,000
MOST_TEXTS = 50  # in one call

Embedding = list[float]


@dataclass(frozen=True)
class Piece:
    """A part of a note. The title goes with every part, so it doesn't lose its topic."""

    title: str
    text: str


class Embedder(Protocol):
    async def embed_pieces(self, pieces: list[Piece]) -> list[Embedding]:
        """One embedding for each piece, in the same order. Raises AiError."""
        ...

    async def embed_question(self, question: str) -> Embedding: ...


class GeminiEmbedder:
    model = MODEL  # evals/compare_models.py tries another one

    def __init__(self, gemini: GeminiKeys, *, record: Callable[[AiCall], None]) -> None:
        self._gemini = gemini
        self._record = record

    # A question and its answer look different, so the model wants to know which one it gets.
    # The formats are from ai.google.dev/gemini-api/docs/embeddings, 27 December 2026.
    async def embed_pieces(self, pieces: list[Piece]) -> list[Embedding]:
        texts = [f"title: {piece.title or 'none'} | text: {piece.text}" for piece in pieces]
        embeddings: list[Embedding] = []
        for start in range(0, len(texts), MOST_TEXTS):
            embeddings += await self._embed("index", texts[start : start + MOST_TEXTS])
        return embeddings

    async def embed_question(self, question: str) -> Embedding:
        [embedding] = await self._embed("search", [f"task: search result | query: {question}"])
        return embedding

    async def _embed(
        self, purpose: str, texts: list[str], task_type: str | None = None
    ) -> list[Embedding]:
        started = time.perf_counter()
        end = CallEnd.FAILED
        tokens: int | None = None
        try:
            # A plain list of strings would give one embedding for all of them together.
            contents = [types.Content(parts=[types.Part.from_text(text=text)]) for text in texts]
            config = types.EmbedContentConfig(output_dimensionality=DIMENSIONS, task_type=task_type)
            response = await self._gemini.call(
                lambda gemini: gemini.aio.models.embed_content(
                    model=self.model, contents=contents, config=config
                )
            )
            if response.usage_metadata is not None:
                tokens = response.usage_metadata.prompt_token_count
            embeddings = [embedding.values or [] for embedding in response.embeddings or []]
            if [len(embedding) for embedding in embeddings] != [DIMENSIONS] * len(texts):
                raise AiError(AiProblem.BAD_ANSWER, "Not one full embedding for each text")
            end = CallEnd.DONE
            return embeddings
        except errors.APIError as error:
            headers = getattr(error.response, "headers", None) or {}
            raise explain_status(error.code, headers.get("retry-after")) from error
        except httpx2.HTTPError as error:
            raise AiError(AiProblem.UNAVAILABLE, type(error).__name__) from error
        except asyncio.CancelledError:
            end = CallEnd.STOPPED
            raise
        finally:
            output_tokens = None if tokens is None else 0  # only the text we send is paid
            self._record(
                AiCall(
                    purpose=purpose,
                    model=self.model,
                    end=end,
                    input_chars=sum(map(len, texts)),
                    output_chars=0,
                    input_tokens=tokens,
                    output_tokens=output_tokens,
                    cost_usd=calculate_cost(self.model, tokens, output_tokens),
                    first_piece_ms=None,
                    duration_ms=round((time.perf_counter() - started) * 1000),
                )
            )
