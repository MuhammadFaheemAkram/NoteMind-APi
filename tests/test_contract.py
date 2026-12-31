"""
The files in contract/ are what the apps test against. Here the real app has to give exactly
those bytes, with a pretend Gemini. After a change that was meant:

    RECORD=1 pytest tests/test_contract.py

Then look at the difference. Something new is fine. Never remove or rename something, because an
app on a phone still needs it.
"""

import json
import os
from collections.abc import AsyncGenerator, Awaitable, Callable, Iterator
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from unittest.mock import AsyncMock, Mock
from uuid import UUID

import httpx2
import pytest
from httpx2 import AsyncClient, Response
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.exceptions import AppError
from app.main import app
from app.repositories.note_repository import NoteRepository
from app.schemas.voice import MAX_RECORDING_BYTES
from app.services.ai_service import ERROR_CODES
from app.services.daily_budget import DailyBudget
from app.services.library import import_project
from app.services.question_service import QuestionService
from app.services.rate_limit import RateLimit
from tests import test_indexer
from tests.ai.fake_gemini import ERROR, Events, completed, connect, delta
from tests.test_indexer import FakeEmbedder, make_indexer

CONTRACT = Path(__file__).parent.parent / "contract"
RECORD = os.environ.get("RECORD") == "1"
REQUEST_ID = "5f2c9a7be1d04c3f"
USER = "3c1d5a52-8f0e-4b7e-9a57-0d6f2b1c4e88"
ANSWER_ID = "0b6f1c1e-7d0c-4a52-9a53-5d1f0c1f2a77"
UNKNOWN_ID = "9d2e4b60-1f3a-4c8e-8b57-2a6c0f9e1d34"
LIBRARY_NOTE = "## Tombstones\nA deleted row stays as a mark, so that other phones hear about it."
LAPTOP = {
    "title": "Laptop",
    "content": "Nayi battery service centre se 32,000 ki hai, 6 months warranty. "
    "Online 24,000 ki, lekin warranty nahi.",
    "created_at": "2027-03-04T18:00:00Z",
    "updated_at": "2027-03-04T18:00:00Z",
}

SUMMARY = ["Login ke liye OTP use hoga, password (پاس ورڈ) nahi", ".\nAPI Fri", "day tak ready."]
TASKS = [
    {
        "quote": "Friday tak API ready karni hai",
        "title": "API ready karni hai",
        "due_text": "Friday tak",
        "due_date": "2027-03-05",
    },
    {"quote": "Logo Bilal se lena hai", "title": "Bilal se logo lena", "due_text": None},
]
TASKS[1]["due_date"] = None


VOICE = {
    "title": "Nadia ke saath meeting",
    "content": "Nadia ke saath meeting Wednesday ko 5 baje office mein hai.",
    "transcript": "نادیہ کے ساتھ meeting Tuesday ko hai, nahi nahi, "
    "Wednesday ko, 5 baje office mein",
}


class Api:
    """What an app does: send a file from contract/requests."""

    def __init__(self, client: AsyncClient, auth: dict[str, str], db: AsyncSession) -> None:
        self.db = db
        self.headers = {**auth, "X-Request-ID": REQUEST_ID}
        self.client = client

    async def send(self, method: str, path: str, request: str | None = None) -> Response:
        body = {} if request is None else {"json": read_json(f"requests/{request}.json")}
        return await self.client.request(method, path, headers=self.headers, **body)

    async def tool(self, request: str, *gemini: dict) -> Response:
        use_gemini(Events(*gemini).response())
        return await self.send("POST", "/api/v1/ai/stream", request)

    async def record(self, audio: bytes, type: str = "audio/m4a") -> Response:
        headers = {**self.headers, "Content-Type": type}
        return await self.client.post("/api/v1/voice", headers=headers, content=audio)

    async def tasks(self, gemini: Response) -> Response:
        use_gemini(gemini)
        return await self.send("POST", "/api/v1/ai/tasks", "tasks")

    async def with_notes(self) -> None:
        await self.send("PUT", "/api/v1/me/ask-my-notes", "ask_my_notes")
        await self.send("PUT", "/api/v1/notes/7f3a", "save_note")
        await self.client.put("/api/v1/notes/81bc", headers=self.headers, json=LAPTOP)
        await import_project(self.db, "devjourney", LIBRARY_NOTE, datetime(2027, 3, 1, tzinfo=UTC))
        await make_indexer(FakeEmbedder()).index_all()

    async def ask(self, request: str, english: str, roman_urdu: str, *answer: str) -> Response:
        await self.with_notes()
        full = json.dumps({"english": english, "roman_urdu": roman_urdu})
        use_gemini(
            Events(delta(full), completed()).response(),
            Events(*map(delta, answer), completed()).response(),
        )
        return await self.send("POST", "/api/v1/ask", request)


def use_gemini(*responses: Response) -> None:
    waiting = list(responses)
    app.state.ai = connect(lambda _: waiting.pop(0), lambda call: None)


def read_json(name: str) -> dict:
    return json.loads((CONTRACT / name).read_text(encoding="utf-8"))


Case = Callable[[Api], Awaitable[Response]]
CASES: dict[str, Case] = {}


def case(name: str) -> Callable[[Case], Case]:
    def add(make: Case) -> Case:
        CASES[name] = make
        return make

    return add


@pytest.fixture(autouse=True)
def fixed(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(test_indexer, "TOPICS", ["login", "battery"])
    app.state.budget = DailyBudget(Decimal(1))
    app.state.embedder = FakeEmbedder()
    database = SessionLocal.kw["bind"]
    yield
    SessionLocal.configure(bind=database)


@pytest.fixture
def api(client: AsyncClient, auth: dict[str, str], db: AsyncSession) -> Api:
    return Api(client, auth, db)


# One note, streamed


@case("streams/summary.sse")
async def summary(api: Api) -> Response:
    return await api.tool("summary", *map(delta, SUMMARY), completed())


@case("streams/no_action_items.sse")
async def no_action_items(api: Api) -> Response:
    return await api.tool("action_items", delta("NONE"), completed())


@case("streams/ask_one_note.sse")
async def ask_one_note(api: Api) -> Response:
    return await api.tool("ask_one_note", delta("OTP se, "), delta("password nahi."), completed())


@case("streams/error_half_way.sse")
async def error_half_way(api: Api) -> Response:
    return await api.tool("summary", delta(SUMMARY[0]), ERROR)


@case("streams/error_bad_answer.sse")
async def error_bad_answer(api: Api) -> Response:
    return await api.tool("summary", delta(SUMMARY[0]), completed("incomplete"))


@case("streams/error_busy.sse")
async def error_busy(api: Api) -> Response:
    use_gemini(httpx2.Response(429, json={"error": {}}))
    return await api.send("POST", "/api/v1/ai/stream", "summary")


@case("streams/error_internal.sse")
async def error_internal(api: Api) -> Response:
    app.state.ai = BrokenAi()
    return await api.send("POST", "/api/v1/ai/stream", "summary")


# All notes, streamed


@case("streams/ask.sse")
async def ask(api: Api) -> Response:
    return await api.ask(
        "ask",
        "How much is the new battery?",
        "Nayi battery kitne ki hai?",
        "Service centre se 32,000 ki, ",
        "6 months warranty ke saath [1].",
    )


@case("streams/ask_follow_up.sse")
async def ask_follow_up(api: Api) -> Response:
    return await api.ask(
        "ask_follow_up",
        "How much is the new battery online?",
        "Nayi battery online kitne ki hai?",
        "Online 24,000 ki hai, ",
        "lekin warranty nahi [1].",
    )


@case("streams/ask_not_in_notes.sse")
async def ask_not_in_notes(api: Api) -> Response:
    return await api.ask(
        "ask_not_in_notes",
        "On which day did I buy the battery?",
        "Battery kis din khareedi thi?",
        "Aap ke notes yeh nahi batatay.",
    )


@case("streams/ask_not_saved.sse")
async def ask_not_saved(api: Api) -> Response:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(QuestionService, "save", AsyncMock(side_effect=OSError))
        return await ask(api)


# All at once


@case("answers/health.json")
async def health(api: Api) -> Response:
    return await api.send("GET", "/health")


@case("answers/tasks.json")
async def tasks(api: Api) -> Response:
    return await api.tasks(Events(delta(json.dumps({"tasks": TASKS})), completed()).response())


@case("answers/no_tasks.json")
async def no_tasks(api: Api) -> Response:
    return await api.tasks(Events(delta('{"tasks": []}'), completed()).response())


@case("answers/voice.json")
async def voice(api: Api, words: str = VOICE["transcript"]) -> Response:
    sentence = {"language": "Roman Urdu", "text": VOICE["content"]}
    note = {"paragraphs": [[sentence]], "title": VOICE["title"]}
    use_gemini(Events(delta(json.dumps(note)), completed()).response())
    app.state.speech = Mock(transcribe=AsyncMock(return_value=words))
    return await api.record(b"sound")


@case("answers/spoken_note.json")
async def spoken_note(api: Api) -> Response:
    await api.send("PUT", "/api/v1/notes/c2d9", "save_spoken_note")
    return await api.send("GET", "/api/v1/notes")


@case("answers/notes.json")
async def notes(api: Api) -> Response:
    await api.send("PUT", "/api/v1/notes/7f3a", "save_note")
    return await api.send("GET", "/api/v1/notes")


@case("answers/no_notes.json")
async def no_notes(api: Api) -> Response:
    return await api.send("GET", "/api/v1/notes")


@case("answers/search.json")
async def search(api: Api) -> Response:
    await api.with_notes()
    return await api.send("POST", "/api/v1/search", "search")


@case("answers/search_by_words.json")
async def search_by_words(api: Api) -> Response:
    app.state.embedder = None
    return await search(api)


# Accounts


@case("answers/register.json")
async def register(api: Api) -> Response:
    return await api.send("POST", "/api/v1/auth/register", "register")


@case("answers/login.json")
async def login(api: Api) -> Response:
    await register(api)
    return await api.send("POST", "/api/v1/auth/login", "login")


@case("answers/refresh.json")
async def refresh(api: Api) -> Response:
    body = {"refresh_token": (await register(api)).json()["refresh_token"]}
    return await api.client.post("/api/v1/auth/refresh", json=body)


@case("answers/me.json")
async def me(api: Api) -> Response:
    api.headers["Authorization"] = f"Bearer {(await register(api)).json()['access_token']}"
    return await api.send("GET", "/api/v1/me")


@case("answers/ask_my_notes.json")
async def ask_my_notes(api: Api) -> Response:
    await me(api)
    return await api.send("PUT", "/api/v1/me/ask-my-notes", "ask_my_notes")


# Errors


@case("errors/409_TOO_MANY_NOTES.json")
async def too_many_notes(api: Api) -> Response:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(NoteRepository, "count_others", AsyncMock(return_value=1_000))
        return await api.send("PUT", "/api/v1/notes/7f3a", "save_note")


@case("errors/409_EMAIL_TAKEN.json")
async def email_taken(api: Api) -> Response:
    await register(api)
    return await register(api)


@case("errors/422_WRONG_INVITE_CODE.json")
async def wrong_invite_code(api: Api) -> Response:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(settings, "signup_code", SecretStr("another-code"))
        return await api.send("POST", "/api/v1/auth/register", "register_with_code")


@case("errors/422_WRONG_PASSWORD.json")
async def wrong_password(api: Api) -> Response:
    await me(api)
    return await api.send("POST", "/api/v1/me/delete", "delete_account")


@case("errors/401_UNAUTHORIZED.json")
async def unauthorized(api: Api) -> Response:
    api.headers["Authorization"] = "Bearer wrong"
    return await no_notes(api)


@case("errors/404_NOT_FOUND.json")
async def not_found(api: Api) -> Response:
    return await api.send("POST", f"/api/v1/ask/{UNKNOWN_ID}/rating", "rating")


@case("errors/413_RECORDING_TOO_LARGE.json")
async def recording_too_large(api: Api) -> Response:
    return await api.record(b"x" * (MAX_RECORDING_BYTES + 1))


@case("errors/415_UNSUPPORTED_RECORDING.json")
async def unsupported_recording(api: Api) -> Response:
    return await api.record(b"sound", "video/mp4")


@case("errors/422_NO_SPEECH.json")
async def no_speech(api: Api) -> Response:
    return await voice(api, "")


@case("errors/422_VALIDATION_ERROR.json")
async def validation_error(api: Api) -> Response:
    use_gemini()
    # The wrong file: tasks need `written_on`.
    return await api.send("POST", "/api/v1/ai/tasks", "summary")


@case("errors/429_DAILY_LIMIT_REACHED.json")
async def daily_limit(api: Api) -> Response:
    noon = datetime(2027, 3, 3, 12, tzinfo=UTC)
    app.state.budget = DailyBudget(Decimal(0), now=lambda: noon)
    return await no_tasks(api)


@case("errors/429_TOO_MANY_REQUESTS.json")
async def too_many_requests(api: Api) -> Response:
    app.state.rate_limit = RateLimit(1, now=lambda: 0.0)
    await no_tasks(api)
    return await no_tasks(api)


@case("errors/500_INTERNAL_ERROR.json")
async def internal_error(api: Api) -> Response:
    app.state.ai = BrokenAi()
    return await api.send("POST", "/api/v1/ai/tasks", "tasks")


@case("errors/502_AI_BUSY.json")
async def ai_busy(api: Api) -> Response:
    return await api.tasks(httpx2.Response(429, json={"error": {}}))


@case("errors/502_AI_BAD_ANSWER.json")
async def ai_bad_answer(api: Api) -> Response:
    return await api.tasks(Events(delta('{"tasks": ['), completed()).response())


@case("errors/502_AI_UNAVAILABLE.json")
async def ai_failed(api: Api) -> Response:
    return await api.tasks(Events(delta('{"tasks": ['), ERROR).response())


@case("errors/503_AI_UNAVAILABLE.json")
async def no_ai(api: Api) -> Response:
    return await api.send("POST", "/api/v1/ai/tasks", "tasks")


@case("errors/503_UNAVAILABLE.json")
async def no_database(api: Api) -> Response:
    SessionLocal.configure(bind=create_async_engine("postgresql+asyncpg://localhost:1/none_test"))
    return await no_notes(api)


class BrokenAi:
    async def stream(self, **_: object) -> AsyncGenerator[str]:
        yield SUMMARY[0]
        raise RuntimeError("secret detail")


# Cut out of summary.sse, because our server never does this on purpose: the connection broke.
CUT_OFF = {
    "streams/stops.sse": lambda text: text[: text.index("\n\n") + 2],
    "streams/stops_inside_an_event.sse": lambda text: text[: text.index("Fri")],
}


def as_file(name: str, response: Response) -> str:
    folder, _, file = name.partition("/")
    if folder == "streams":
        assert (response.status_code, response.headers["Content-Type"]) == (
            200,
            "text/event-stream; charset=utf-8",
        )
        last = json.loads(response.text.strip().split("\n\n")[-1].removeprefix("data: "))
        if last.get("id"):  # a new one every time
            return response.text.replace(str(UUID(last["id"])), ANSWER_ID)
        return response.text
    body = response.json()
    if folder == "errors":
        assert file == f"{response.status_code}_{body['code']}.json"
        kept = {key: response.headers[key] for key in ("Retry-After",) if key in response.headers}
        body = {"status": response.status_code, "headers": kept, "body": body}
    else:
        assert response.status_code == (201 if file == "register.json" else 200)
        body = without_secrets(body)
    return json.dumps(body, indent=2, ensure_ascii=False) + "\n"


def without_secrets(body: dict) -> dict:
    """The tokens and the id of the user are new every time."""
    if "access_token" in body:
        body = {**body, "access_token": "THE-ACCESS-TOKEN", "refresh_token": "THE-REFRESH-TOKEN"}
        return {**body, "user": {**body["user"], "id": USER}}
    return {**body, "id": USER} if "email" in body else body


def compare(name: str, text: str) -> None:
    path = CONTRACT / name
    if RECORD:
        path.write_bytes(text.encode())
    assert path.read_bytes().decode() == text


@pytest.mark.parametrize("name", CASES)
async def test_the_api_still_gives_this(api: Api, name: str) -> None:
    compare(name, as_file(name, await CASES[name](api)))


@pytest.mark.parametrize("name", CUT_OFF)
async def test_a_stream_that_stops_is_the_start_of_a_whole_one(api: Api, name: str) -> None:
    whole = as_file("streams/summary.sse", await summary(api))
    compare(name, CUT_OFF[name](whole))


async def test_logging_out_has_no_body(api: Api) -> None:
    session = (await register(api)).json()
    api.headers["Authorization"] = f"Bearer {session['access_token']}"
    body = {"refresh_token": session["refresh_token"]}

    logged_out = await api.client.post("/api/v1/auth/logout", json=body)

    assert read_json("requests/refresh.json").keys() == body.keys()
    assert (logged_out.status_code, logged_out.content) == (204, b"")


async def test_a_rating_has_no_body(api: Api) -> None:
    response = await ask(api)
    id = json.loads(response.text.strip().split("\n\n")[-1].removeprefix("data: "))["id"]

    rated = await api.send("POST", f"/api/v1/ask/{id}/rating", "rating")

    assert (rated.status_code, rated.content) == (204, b"")


async def test_saving_and_deleting_a_note_have_no_body(api: Api) -> None:
    for method, path, request in (
        ("PUT", "/api/v1/notes/7f3a", "save_note"),
        ("DELETE", "/api/v1/notes/7f3a", None),
        ("DELETE", "/api/v1/notes", None),
    ):
        response = await api.send(method, path, request)
        assert (response.status_code, response.content) == (204, b"")


def test_every_file_is_used_and_explained() -> None:
    files = {str(path.relative_to(CONTRACT)) for path in CONTRACT.rglob("*.*")} - {"README.md"}
    source = Path(__file__).read_text(encoding="utf-8")
    readme = (CONTRACT / "README.md").read_text(encoding="utf-8")

    assert {file for file in files if not file.startswith("requests/")} == {*CASES, *CUT_OFF}
    for file in files:
        assert f"`{file}`" in readme
        if file.startswith("requests/"):
            assert f'"{Path(file).stem}"' in source or f'"{file}"' in source


def test_every_error_code_has_a_file() -> None:
    codes = {error.code for error in AppError.__subclasses__() if "code" in vars(error)}
    codes |= {*ERROR_CODES.values(), "VALIDATION_ERROR", "INTERNAL_ERROR"}

    assert {path.stem.split("_", 1)[1] for path in (CONTRACT / "errors").iterdir()} == codes
