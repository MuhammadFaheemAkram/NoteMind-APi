"""
See which made-up notes are close to a sentence. Calls the real Gemini.

    python -m scripts.try_embeddings
    python -m scripts.try_embeddings "doctor ne kya kaha?"

1 means the same direction, and 0 means nothing in common. Only the order tells you something:
two texts about different things can still have 0.5.
"""

import argparse
import asyncio

from app.ai.call_log import log_call
from app.ai.client import AiError, connect_to_gemini
from app.ai.embeddings import Embedding, GeminiEmbedder, Piece
from app.core.config import settings

NOTES = [
    "Take the car to the mechanic",
    "Gaari ka tyre change karwana hai",
    "Ammi ki dawai le aani hai",
    "Pick up the medicine for mum",
    "Buy a birthday cake for Zara",
    "Zara ki salgirah ke liye cake lena hai",
    "Fix the login bug before the release",
    "Bijli ka bill jama karwana hai",
    "Pay the electricity bill",
    "Book a hotel in Istanbul",
]
QUESTIONS = [
    "Gaari ki service karwani hai",
    "What does my mother need?",
    "light ka bill kab dena hai?",
    "Which party do I have to prepare?",
    "kaunsa software masla theek karna hai?",
    "Where will we sleep on our trip?",
]


def closeness(one: Embedding, other: Embedding) -> float:
    """The cosine. Our embeddings all have length 1, so multiplying and adding is enough."""
    return sum(a * b for a, b in zip(one, other, strict=True))


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question", nargs="*", help="one or more, instead of the built-in ones")
    questions = parser.parse_args().question or QUESTIONS
    if not settings.gemini_api_key or not settings.gemini_api_key.get_secret_value():
        parser.exit(1, "Add GEMINI_API_KEY to .env first.\n")

    gemini = connect_to_gemini(settings.gemini_api_key.get_secret_value())
    embedder = GeminiEmbedder(gemini, record=log_call)
    try:
        notes = await embedder.embed_pieces([Piece("", note) for note in NOTES])
        for question in questions:
            place = await embedder.embed_question(question)
            scores = [closeness(place, note) for note in notes]
            print(f"\n{question}")
            for score, note in sorted(zip(scores, NOTES, strict=True), reverse=True)[:4]:
                print(f"  {score:.2f}  {note}")
    except AiError as error:
        print(f"Failed: {error.problem}. {error}")
    finally:
        await gemini.aio.aclose()


if __name__ == "__main__":
    asyncio.run(main())
