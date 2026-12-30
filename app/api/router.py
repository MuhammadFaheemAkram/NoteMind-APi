"""
Collects all versioned routers. main.py mounts this under /api/v1.
The login is checked here, once, so a new endpoint can't forget it.
"""

from fastapi import APIRouter, Depends

from app.api.deps import get_current_user
from app.api.routes import ai, ask, auth, me, notes, search, voice
from app.schemas.errors import ErrorResponse

INVALID = {422: {"model": ErrorResponse, "description": "Invalid input."}}

private_router = APIRouter(
    dependencies=[Depends(get_current_user)],
    responses={
        401: {"model": ErrorResponse, "description": "The access token is missing or too old."},
        **INVALID,
    },
)
private_router.include_router(ai.router)
private_router.include_router(ask.router)
private_router.include_router(me.router)
private_router.include_router(notes.router)
private_router.include_router(search.router)
private_router.include_router(voice.router)

api_router = APIRouter()
api_router.include_router(auth.router, responses=INVALID)  # the only one without a login
api_router.include_router(private_router)
