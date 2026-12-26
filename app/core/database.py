"""The connection to PostgreSQL, async like the rest."""

import logging
from collections.abc import AsyncIterator

from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import settings
from app.core.exceptions import DatabaseUnavailableError

logger = logging.getLogger(__name__)

# OSError: nothing listens at the address, and asyncpg doesn't wrap it.
NO_DATABASE = (OperationalError, InterfaceError, PoolTimeoutError, OSError)


def create_db_engine(database_url: str) -> AsyncEngine:
    return create_async_engine(
        database_url,
        pool_pre_ping=True,
        # Without this, an error message holds the values of the query: the text of a note.
        hide_parameters=True,
        connect_args={"server_settings": {"timezone": "UTC"}},
    )


engine = create_db_engine(settings.database_url)
# expire_on_commit=False: async code can't reload a value behind our back after a commit.
SessionLocal = async_sessionmaker(engine, autoflush=False, expire_on_commit=False)


async def get_db() -> AsyncIterator[AsyncSession]:
    """One session for one request. An error of the endpoint passes through here too."""
    try:
        async with SessionLocal() as session:
            yield session
    except NO_DATABASE as error:
        logger.error("No database: %s", type(error).__name__)
        raise DatabaseUnavailableError("Please try again in a moment.") from error
