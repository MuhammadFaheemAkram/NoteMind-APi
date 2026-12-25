"""
Application entry point.

Run (project root, virtual env active):
    uvicorn app.main:app --reload --port 8018

Docs: http://127.0.0.1:8018/docs
"""

from fastapi import FastAPI

from app.api.router import api_router
from app.api.routes import health
from app.core.config import settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import setup_logging
from app.core.middleware import RequestContextMiddleware

# Configure logging first, so everything below can log.
setup_logging(settings.log_level, settings.log_json)

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="The AI assistant behind the NoteMind apps.",
)
register_exception_handlers(app)
app.add_middleware(RequestContextMiddleware)
app.include_router(health.router)
app.include_router(api_router, prefix=settings.api_v1_prefix)
