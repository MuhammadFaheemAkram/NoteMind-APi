import os
from collections.abc import AsyncIterator
from decimal import Decimal
from uuid import UUID

# Before the app is imported, and stronger than .env: the tests never see my real token or key.
os.environ["JWT_SECRET_KEY"] = "only-for-tests-0123456789-0123456789"
os.environ["GEMINI_API_KEY"] = ""
os.environ["SIGNUP_CODE"] = ""
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+asyncpg://localhost:5432/notemind_test_db"
)
assert "test" in TEST_DATABASE_URL.rsplit("/", 1)[-1], "The tests empty this database"
os.environ["DATABASE_URL"] = TEST_DATABASE_URL

import asyncio  # noqa: E402

import pytest  # noqa: E402
from fastapi import APIRouter, FastAPI  # noqa: E402
from httpx2 import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine  # noqa: E402
from sqlalchemy.pool import NullPool  # noqa: E402

from app.api.router import private_router  # noqa: E402
from app.core.database import SessionLocal  # noqa: E402
from app.core.exceptions import register_exception_handlers  # noqa: E402
from app.core.middleware import RequestContextMiddleware  # noqa: E402
from app.core.security import create_access_token  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base, User  # noqa: E402
from app.services.daily_budget import DailyBudget, DailyUserLimit  # noqa: E402
from app.services.rate_limit import LoginLimit, RateLimit  # noqa: E402

USER_ID = UUID("5e5e5e5e-1111-4222-8333-444444444444")  # in every test with a database

# Every test has its own event loop, and a connection can't move to another one: no pool.
test_engine = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool, hide_parameters=True)
SessionLocal.configure(bind=test_engine)


def bearer(user_id: UUID) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user_id)}"}


async def add_user(db: AsyncSession, id: UUID, email: str) -> None:
    """Without a password: hashing is slow, and only the tests of the login need one."""
    db.add(User(id=id, name="Sara", email=email, password_hash="none"))
    await db.commit()


def client_for(api: FastAPI) -> AsyncClient:
    # raise_app_exceptions=False: a crash gives a 500, as with a real server.
    transport = ASGITransport(app=api, raise_app_exceptions=False)
    return AsyncClient(transport=transport, base_url="http://test")


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    """The real app, without a token."""
    async with client_for(app) as client:
        yield client


@pytest.fixture
async def probe_client() -> AsyncIterator[AsyncClient]:
    """
    A small app with the real token check, errors and middleware, plus
    endpoints that only exist to test those.
    """
    probe = APIRouter(dependencies=private_router.dependencies)

    @probe.get("/hello")
    async def hello() -> dict[str, str]:
        return {"hello": "world"}

    @probe.get("/number")
    async def number(value: int) -> int:
        return value

    @probe.get("/crash")
    async def crash() -> None:
        raise RuntimeError("secret detail")

    api = FastAPI()
    register_exception_handlers(api)
    api.add_middleware(RequestContextMiddleware)
    api.include_router(probe, prefix="/api/v1")
    async with client_for(api) as client:
        yield client


@pytest.fixture(autouse=True)
def new_state() -> None:
    """
    As when the server starts, but all tests run in the same minute, so the limit is high. Not
    with monkeypatch: it deletes from app.state what it should put back.
    """
    app.state.ai = app.state.speech = app.state.embedder = app.state.indexer = None
    app.state.budget = DailyBudget(Decimal(1))
    app.state.user_limit = DailyUserLimit(1_000)
    app.state.rate_limit = RateLimit(1_000)
    app.state.login_limit = LoginLimit(1_000, 1_000)


@pytest.fixture
def auth(db: AsyncSession) -> dict[str, str]:
    """USER_ID is logged in."""
    return bearer(USER_ID)


@pytest.fixture(scope="session")
def tables() -> None:
    """New tables from the models, once. Only for tests that ask for `db`."""

    async def create() -> None:
        async with test_engine.begin() as connection:
            await connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            await connection.run_sync(Base.metadata.drop_all)
            await connection.run_sync(Base.metadata.create_all)

    asyncio.run(create())


@pytest.fixture
async def db(tables: None) -> AsyncIterator[AsyncSession]:
    """Only one user in the database, the same database that the app uses."""
    names = ", ".join(table.name for table in Base.metadata.sorted_tables)
    async with test_engine.begin() as connection:
        await connection.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))
    async with SessionLocal() as session:
        await add_user(session, USER_ID, "sara@example.com")
        yield session
