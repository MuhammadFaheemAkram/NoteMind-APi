from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.client import AiClient
from app.core.database import get_db
from app.core.exceptions import AiUnavailableError
from app.services.daily_budget import DailyBudget


async def get_budget(request: Request) -> DailyBudget:
    return request.app.state.budget


async def get_ai(request: Request, budget: Annotated[DailyBudget, Depends(get_budget)]) -> AiClient:
    """The AI, when it is set up, there is money left for today, and nobody asks too fast."""
    ai: AiClient | None = request.app.state.ai
    if ai is None:
        raise AiUnavailableError("The AI is not set up on this server.")
    budget.check()
    request.app.state.rate_limit.check()
    return ai


Budget = Annotated[DailyBudget, Depends(get_budget)]
Ai = Annotated[AiClient, Depends(get_ai)]
Db = Annotated[AsyncSession, Depends(get_db)]
