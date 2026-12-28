from typing import Annotated
from uuid import UUID

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
)

from app.schemas.notes import without_nul


def _small_letters(value: object) -> object:
    """So that Ali@x.com and ali@x.com are one account."""
    return value.strip().lower() if isinstance(value, str) else value


Email = Annotated[EmailStr, BeforeValidator(_small_letters)]
# An end, because hashing a password of some megabytes would keep the server busy.
Password = Annotated[str, StringConstraints(min_length=8, max_length=128)]
Name = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=50),
    BeforeValidator(lambda value: without_nul(value) if isinstance(value, str) else value),
]
RefreshTokenText = Annotated[str, Field(min_length=1, max_length=200)]


class RegisterRequest(BaseModel):
    name: Name
    email: Email
    password: Password
    invite_code: str | None = Field(
        default=None, max_length=100, description="Needed when this server is only for friends."
    )


class LoginRequest(BaseModel):
    email: Email
    password: str = Field(max_length=128)  # a short one is just wrong, and not an invalid field


class RefreshRequest(BaseModel):
    refresh_token: RefreshTokenText


class DeleteAccountRequest(BaseModel):
    password: str = Field(max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    email: str
    ask_my_notes: bool = Field(description="If Gemini may prepare all notes for questions.")


class AskMyNotesRequest(BaseModel):
    on: bool


class SessionResponse(BaseModel):
    """The same for sign up, log in and refresh."""

    access_token: str = Field(description="For `Authorization: Bearer`, in every other request.")
    expires_in: int = Field(description="Seconds. After that, refresh.")
    refresh_token: str = Field(description="Works once. A refresh gives the next one.")
    refresh_expires_in: int = Field(description="Seconds. After that, the user logs in again.")
    user: UserOut
