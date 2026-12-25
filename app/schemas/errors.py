"""The one error shape (app/core/exceptions.py), so /openapi.json documents it."""

from pydantic import BaseModel, Field


class FieldError(BaseModel):
    field: str | None = Field(description="Dotted for nested fields; null for the whole body.")
    location: str | None = Field(description="body | query | path | header")
    message: str


class ErrorResponse(BaseModel):
    detail: str = Field(description="For people: the wording may change any time.")
    code: str = Field(description="For code: this is the contract.")
    errors: list[FieldError] | None = Field(default=None, description="Only for VALIDATION_ERROR.")
    requestId: str = Field(description="Also in the X-Request-ID header.")
