"""
Collects all versioned routers. main.py mounts this under /api/v1.
The token is checked here, once, so a new endpoint can't forget it.
"""

from fastapi import APIRouter, Depends

from app.api.routes import ai, ask, notes, search
from app.core.security import require_access_token
from app.schemas.errors import ErrorResponse

api_router = APIRouter(
    dependencies=[Depends(require_access_token)],
    responses={
        401: {"model": ErrorResponse, "description": "The token is missing or wrong."},
        422: {"model": ErrorResponse, "description": "Invalid input."},
    },
)
api_router.include_router(ai.router)
api_router.include_router(ask.router)
api_router.include_router(notes.router)
api_router.include_router(search.router)
