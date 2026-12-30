"""
Application entry point.

Run (project root, virtual env active):
    uvicorn app.main:app --reload --port 8018

Docs: http://127.0.0.1:8018/docs
"""

import asyncio
import logging
from collections.abc import AsyncIterator, Coroutine
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.ai.call_log import log_call
from app.ai.client import AiCall, GeminiClient, connect_to_gemini
from app.ai.embeddings import GeminiEmbedder
from app.ai.speech import GOOGLE_SPEECH, GeminiTranscriber
from app.api.router import api_router
from app.api.routes import health
from app.core.config import settings
from app.core.database import NO_DATABASE, SessionLocal, engine
from app.core.exceptions import register_exception_handlers
from app.core.logging import setup_logging
from app.core.middleware import RequestContextMiddleware
from app.services.call_log import CallLog
from app.services.daily_budget import DailyBudget, DailyUserLimit
from app.services.indexer import Indexer
from app.services.rate_limit import LoginLimit, RateLimit

# Configure logging first, so everything below can log.
setup_logging(settings.log_level, settings.log_json)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def running(work: Coroutine[None, None, None]) -> AsyncIterator[None]:
    """Work in the background, until the server stops."""
    task = asyncio.create_task(work)
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


@asynccontextmanager
async def connected_ai(api: FastAPI) -> AsyncIterator[None]:
    if settings.gemini_api_key is None or not settings.gemini_api_key.get_secret_value():
        logger.warning("No GEMINI_API_KEY: the AI endpoints answer 503")
        yield
        return

    budget: DailyBudget = api.state.budget
    calls = CallLog(SessionLocal)
    try:
        budget.add_earlier(await calls.spent_today())
    except NO_DATABASE:
        logger.error("No database: the daily limit starts at zero")

    def record(call: AiCall) -> None:
        log_call(call)
        calls.add(call, budget.add(call))

    gemini = connect_to_gemini(settings.gemini_api_key.get_secret_value())
    embedder = GeminiEmbedder(gemini, record=record)
    indexer = Indexer(embedder, budget, SessionLocal)
    async with running(calls.run()):
        async with running(indexer.run()):
            api.state.ai = GeminiClient(gemini, model=settings.gemini_model, record=record)
            api.state.speech = GeminiTranscriber(gemini, model=GOOGLE_SPEECH, record=record)
            api.state.embedder = embedder
            api.state.indexer = indexer
            yield
            api.state.ai = api.state.speech = api.state.embedder = api.state.indexer = None
        await calls.finish()
    await gemini.aio.aclose()


@asynccontextmanager
async def lifespan(api: FastAPI) -> AsyncIterator[None]:
    """One connection to Gemini, and one pool to the database, for the life of the server."""
    async with connected_ai(api):
        yield
    await engine.dispose()


app = FastAPI(
    lifespan=lifespan,
    title=settings.app_name,
    version=settings.app_version,
    description="The AI assistant behind the NoteMind apps.",
)
# Set at startup, when there is a key.
app.state.ai = app.state.speech = app.state.embedder = app.state.indexer = None
app.state.budget = DailyBudget(settings.daily_limit_usd)
app.state.user_limit = DailyUserLimit(settings.ai_requests_per_user_per_day)
app.state.rate_limit = RateLimit(settings.ai_requests_per_minute)
app.state.login_limit = LoginLimit(
    settings.logins_per_minute_per_email, settings.logins_per_minute_per_address
)
register_exception_handlers(app)
app.add_middleware(RequestContextMiddleware)
app.include_router(health.router)
app.include_router(api_router, prefix=settings.api_v1_prefix)
