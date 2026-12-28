from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import AiClient
from app.core.database import get_db
from app.core.exceptions import AiUnavailableError, UnauthorizedError
from app.core.security import InvalidTokenError, read_access_token
from app.models import User
from app.repositories.user_repository import UserRepository
from app.services.daily_budget import DailyBudget

# auto_error=False: we raise our own error, in our own format.
bearer = HTTPBearer(auto_error=False, description="The access_token from a login")


async def get_budget(request: Request) -> DailyBudget:
    return request.app.state.budget


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> User:
    if credentials is None:
        raise UnauthorizedError("Please log in.")
    try:
        user_id = read_access_token(credentials.credentials)
    except InvalidTokenError:
        raise UnauthorizedError("The access token is not valid any more.") from None
    # Every time, so that a deleted account is out at once.
    user = await UserRepository(db).get(user_id)
    await db.commit()  # an answer of the AI takes seconds, and doesn't need the connection
    if user is None:
        raise UnauthorizedError("This account doesn't exist any more.")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


async def get_ai(
    request: Request, user: CurrentUser, budget: Annotated[DailyBudget, Depends(get_budget)]
) -> AiClient:
    """The AI, when it is set up, there is something left for today, and nobody asks too fast."""
    state = request.app.state
    if state.ai is None:
        raise AiUnavailableError("The AI is not set up on this server.")
    budget.check()
    # Before the limit for everybody: who has nothing left must not take the places of others.
    state.user_limit.check(user.id)
    state.rate_limit.check()
    state.user_limit.add(user.id)
    return state.ai


Budget = Annotated[DailyBudget, Depends(get_budget)]
Ai = Annotated[AiClient, Depends(get_ai)]
Db = Annotated[AsyncSession, Depends(get_db)]
