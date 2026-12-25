"""One private token instead of accounts: I am the only user."""

import secrets
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import settings
from app.core.exceptions import UnauthorizedError

# auto_error=False: we raise our own error, in our own format.
bearer = HTTPBearer(auto_error=False, description="ACCESS_TOKEN from the server's .env")


async def require_access_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> None:
    if credentials is None:
        raise UnauthorizedError("An access token is required.")
    expected = settings.access_token.get_secret_value()
    # compare_digest takes the same time for every wrong token, so timing gives nothing away.
    # Bytes, because it refuses text with non-ASCII characters.
    if not secrets.compare_digest(credentials.credentials.encode(), expected.encode()):
        raise UnauthorizedError("The access token is not valid.")
