"""The guide is all that an app developer reads, so it has to be complete and true."""

import json
import re
from pathlib import Path

import pytest

from app.core.config import Settings
from app.main import app
from app.schemas import ai, notes, search, voice

ROOT = Path(__file__).parent.parent
CONTRACT = ROOT / "contract"
GUIDE = (ROOT / "docs" / "API_GUIDE.md").read_text(encoding="utf-8")


def blocks(language: str) -> list[str]:
    return re.findall(rf"^```{language}\n(.*?)\n```$", GUIDE, re.DOTALL | re.MULTILINE)


def test_every_endpoint_is_explained() -> None:
    headings = set(re.findall(r"^### `(\w+ \S+)`$", GUIDE, re.MULTILINE))
    endpoints = {
        f"{method.upper()} {path}"
        for path, methods in app.openapi()["paths"].items()
        for method in methods
    }

    assert headings == endpoints


def test_the_examples_are_the_recorded_ones() -> None:
    files = [json.loads(path.read_text(encoding="utf-8")) for path in CONTRACT.rglob("*.json")]
    bodies = files + [file["body"] for file in files if "body" in file]
    streams = [path.read_text(encoding="utf-8").strip() for path in CONTRACT.rglob("*.sse")]

    assert blocks("json") and all(json.loads(block) in bodies for block in blocks("json"))
    assert blocks("text") and all(block in streams for block in blocks("text"))
    for name in re.findall(r"@(contract/\S+)", GUIDE):
        assert (ROOT / name).exists()


def test_every_error_is_explained() -> None:
    for path in (CONTRACT / "errors").iterdir():
        status, code = path.stem.split("_", 1)
        assert f"| {status} | `{code}` |" in GUIDE


@pytest.mark.parametrize(
    ("row", "limit"),
    [
        ("A recording for", voice.MAX_RECORDING_BYTES),
        ("Notes in one account", notes.MAX_NOTES_IN_ACCOUNT),
        ("Text of a note in the account", notes.MAX_NOTE_LENGTH),
        ("Text of a note for", 20_000),
        ("A question", 500),
        ("A search", 1_000),
        ("Questions before this one", ai.MOST_TURNS),
        ("Requests to", Settings.model_fields["ai_requests_per_minute"].default),
        ("AI answers for one user", Settings.model_fields["ai_requests_per_user_per_day"].default),
        ("Tries to log in", Settings.model_fields["logins_per_minute_per_email"].default),
        ("AI cost", Settings.model_fields["daily_limit_usd"].default),
    ],
)
def test_the_limits_are_right(row: str, limit: object) -> None:
    [line] = [line for line in GUIDE.splitlines() if line.startswith(f"| {row}")]
    assert re.search(rf"\| \$?{limit:,}\b", line)


def test_the_lengths_are_the_ones_in_the_schemas() -> None:
    schemas = app.openapi()["components"]["schemas"]

    def longest(schema: str, field: str) -> int:
        return schemas[schema]["properties"][field]["maxLength"]

    assert longest(ai.StreamRequest.__name__, "content") == 20_000
    assert longest(ai.TasksRequest.__name__, "content") == 20_000
    assert longest(ai.AskRequest.__name__, "question") == 500
    assert longest(search.SearchRequest.__name__, "query") == 1_000
    assert longest(ai.TurnIn.__name__, "answer") == 10_000
