"""
Turn my recordings into text in three ways, and count the facts of voice.md that are right.

    python -m evals.run_voice --note "first run"
    python -m evals.run_voice --note "with languages" --only scribe_v3

The recordings and the transcripts stay in evals/private/voice, which is never committed. Read
transcripts.md too: code only looks at the facts.
"""

import argparse
import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import date
from functools import partial
from pathlib import Path

import httpx2

from app.ai.client import AiCall, AiError, connect_to_gemini
from app.ai.speech import (
    ELEVENLABS_SPEECH,
    GOOGLE_SPEECH,
    PROMPT,
    ElevenLabsTranscriber,
    GeminiTranscriber,
    Recording,
    Transcriber,
)
from app.core.config import settings
from evals.run import NothingLeftToday, keep_trying, one_by_one
from evals.run_tasks import share
from evals.voice_facts import Fact, Kind, latin_share, load_facts

FOLDER = Path(__file__).parent / "private" / "voice"
TRANSCRIPTS = FOLDER / "transcripts.md"
SCORES = Path(__file__).parent / "VOICE_SCORES.md"
TYPES = {
    ".m4a": "audio/m4a",
    ".mp3": "audio/mp3",
    ".wav": "audio/wav",
    ".ogg": "audio/ogg",
    ".aac": "audio/aac",
}
HEADER = """# Scores for speech to text

My own recordings of the made-up situations in `voice.md`. Code checks if each name, number, date
and English word is in the transcript, in any letters. A translated word is wrong. "Latin letters"
is how much of the text is written like my notes, and not in Urdu or Hindi letters.

| Date | Model | What changed | Runs | Names | Numbers | Dates | English words | All | Latin letters | Usual seconds | Cost |
|---|---|---|---|---|---|---|---|---|---|---|---|
"""  # noqa: E501


@dataclass(frozen=True)
class Transcript:
    id: str
    text: str


def load_recordings(ids: list[str], folder: Path = FOLDER) -> dict[str, Recording]:
    found: dict[str, Recording] = {}
    for id in ids:
        files = [
            folder / f"{id}{ending}" for ending in TYPES if (folder / f"{id}{ending}").exists()
        ]
        if len(files) > 1:
            raise ValueError(f"{id} has more than one recording")
        if files:
            found[id] = Recording(files[0].read_bytes(), TYPES[files[0].suffix])
    return found


@asynccontextmanager
async def three_ways(calls: list[AiCall]) -> AsyncIterator[list[Transcriber]]:
    """Without a key for one of the services, only the others."""
    ways: list[Transcriber] = []
    gemini_key = settings.gemini_api_key.get_secret_value() if settings.gemini_api_key else ""
    eleven_key = (
        settings.elevenlabs_api_key.get_secret_value() if settings.elevenlabs_api_key else ""
    )
    gemini = connect_to_gemini(gemini_key) if gemini_key else None
    async with httpx2.AsyncClient() as http:
        if gemini:
            chat = settings.gemini_model
            ways += [
                GeminiTranscriber(gemini, model=GOOGLE_SPEECH, record=calls.append),
                GeminiTranscriber(gemini, model=chat, record=calls.append, instructions=PROMPT),
            ]
        if eleven_key:
            ways.append(ElevenLabsTranscriber(http, api_key=eleven_key, record=calls.append))
        try:
            yield ways
        finally:
            if gemini:
                await gemini.aio.aclose()


async def listen(way: Transcriber, id: str, recording: Recording) -> Transcript:
    text = await keep_trying(lambda: way.transcribe(recording), f"{way.model} {id}")
    return Transcript(id, text)


def score_line(
    model: str,
    what_changed: str,
    times: int,
    facts: dict[str, list[Fact]],
    transcripts: list[Transcript],
    calls: list[AiCall],
) -> str:
    checked = [(fact.kind, fact.is_in(t.text)) for t in transcripts for fact in facts[t.id]]

    def count(*kinds: Kind) -> str:
        right = [ok for kind, ok in checked if kind in kinds]
        return share(sum(right), len(right))

    seconds = sorted(call.duration_ms / 1000 for call in calls)
    return (
        f"| {date.today()} | {model} | {what_changed.replace('|', '/')} | {times} "
        f"| {count(Kind.NAME)} | {count(Kind.NUMBER)} | {count(Kind.DATE)} | {count(Kind.WORD)} "
        f"| {count(*Kind)} | {latin_share(' '.join(t.text for t in transcripts)):.0%} "
        f"| {seconds[len(seconds) // 2]:.1f} | ${sum(call.cost_usd or 0 for call in calls):.4f} |"
    )


def describe(facts: dict[str, list[Fact]], by_model: dict[str, list[Transcript]]) -> str:
    """The first transcript of each way under each other, and the facts that were missed."""
    lines = ["# Transcripts", ""]
    for id, expected in facts.items():
        if not any(t.id == id for transcripts in by_model.values() for t in transcripts):
            continue
        lines += [f"## {id}", ""]
        for model, transcripts in by_model.items():
            texts = [t.text for t in transcripts if t.id == id]
            if not texts:
                continue
            lines += [f"**{model}:** {texts[0]}", ""]
            for fact in expected:
                missed = sum(not fact.is_in(text) for text in texts)
                if missed:
                    lines.append(
                        f"- missed in {missed} of {len(texts)}: {fact.kind} {fact.spellings[0]}"
                    )
            lines.append("")
    return "\n".join(lines)


async def run_way(
    way: Transcriber, recordings: dict[str, Recording], times: int, pause: float
) -> list[Transcript] | str:
    """The transcripts, or why there are none: half a run gives no score."""
    todo = [(id, recording) for _ in range(times) for id, recording in recordings.items()]
    try:
        answers = await one_by_one([partial(listen, way, *one) for one in todo], pause)
    except NothingLeftToday as error:
        return f"The calls of today are used up. {error}."
    failed = [
        f"{id}: {answer.problem}. {answer}"
        for (id, _), answer in zip(todo, answers, strict=True)
        if isinstance(answer, AiError)
    ]
    if failed:
        return "\n  ".join(["These failed:", *failed])
    return [answer for answer in answers if isinstance(answer, Transcript)]


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--note", required=True, help="what you changed since the last run")
    parser.add_argument("--times", type=int, default=3, help="runs for each recording")
    parser.add_argument("--pause", type=float, default=4.2, help="seconds between two calls")
    parser.add_argument("--only", help="one model, such as scribe_v3")
    options = parser.parse_args()

    facts = load_facts()
    recordings = load_recordings(list(facts))
    if not recordings:
        parser.exit(1, f"No recordings in {FOLDER}. See evals/voice.md.\n")
    missing = [id for id in facts if id not in recordings]

    calls: list[AiCall] = []
    async with three_ways(calls) as ways:
        used = [way for way in ways if options.only in (None, way.model)]
        if not used:
            parser.exit(1, "No key for this model in .env, or a wrong name.\n")
        results = await asyncio.gather(
            *(run_way(way, recordings, options.times, options.pause) for way in used)
        )

    by_model: dict[str, list[Transcript]] = {}
    lines: list[str] = []
    for way, result in zip(used, results, strict=True):
        if isinstance(result, str):
            print(f"\n{way.model}: no score. {result}")
            continue
        by_model[way.model] = result
        own_calls = [call for call in calls if call.model == way.model]
        lines.append(score_line(way.model, options.note, options.times, facts, result, own_calls))
    if not lines:
        parser.exit(1, "Nothing saved.\n")
    TRANSCRIPTS.write_text(describe(facts, by_model), encoding="utf-8")
    print("\n" + "\n".join(lines))
    print(f"\nThe words are in {TRANSCRIPTS}")
    if ELEVENLABS_SPEECH not in by_model and options.only is None:
        print("Without ElevenLabs: add ELEVENLABS_API_KEY to .env.")
    if missing:
        print(f"Not saved as a score, because these are not recorded yet: {', '.join(missing)}")
        return
    before = SCORES.read_text(encoding="utf-8") if SCORES.exists() else HEADER
    SCORES.write_text(before + "\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(main())
