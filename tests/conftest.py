import os
from collections.abc import AsyncIterator

TEST_TOKEN = "only-for-tests-0123456789-0123456789"

# Before the app is imported, and stronger than .env: the tests never see my real token or key.
os.environ["ACCESS_TOKEN"] = TEST_TOKEN
os.environ["GEMINI_API_KEY"] = ""

import pytest  # noqa: E402
from fastapi import APIRouter, FastAPI  # noqa: E402
from httpx2 import ASGITransport, AsyncClient  # noqa: E402

from app.api.router import api_router  # noqa: E402
from app.core.exceptions import register_exception_handlers  # noqa: E402
from app.core.middleware import RequestContextMiddleware  # noqa: E402
from app.main import app  # noqa: E402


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
    probe = APIRouter(dependencies=api_router.dependencies)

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


@pytest.fixture
def auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {TEST_TOKEN}"}
