"""
Application entry point.

Run (project root, virtual env active):
    uvicorn app.main:app --reload --port 8018

Docs: http://127.0.0.1:8018/docs
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.ai.call_log import log_call
from app.ai.client import AiCall, GeminiClient, connect_to_gemini
from app.api.router import api_router
from app.api.routes import health
from app.core.config import settings
from app.core.database import engine
from app.core.exceptions import register_exception_handlers
from app.core.logging import setup_logging
from app.core.middleware import RequestContextMiddleware
from app.services.daily_budget import DailyBudget

# Configure logging first, so everything below can log.
setup_logging(settings.log_level, settings.log_json)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def connected_ai(api: FastAPI) -> AsyncIterator[None]:
    if settings.gemini_api_key is None or not settings.gemini_api_key.get_secret_value():
        logger.warning("No GEMINI_API_KEY: the AI endpoints answer 503")
        yield
        return

    def record(call: AiCall) -> None:
        log_call(call)
        api.state.budget.add(call)

    gemini = connect_to_gemini(settings.gemini_api_key.get_secret_value())
    api.state.ai = GeminiClient(gemini, model=settings.gemini_model, record=record)
    yield
    api.state.ai = None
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
app.state.ai = None  # set at startup, when there is a key
app.state.budget = DailyBudget(settings.daily_limit_usd)
register_exception_handlers(app)
app.add_middleware(RequestContextMiddleware)
app.include_router(health.router)
app.include_router(api_router, prefix=settings.api_v1_prefix)
