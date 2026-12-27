from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, String, false, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class User(Base):
    """An account. Deleting it deletes everything that belongs to it, in all tables."""

    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    name: Mapped[str] = mapped_column(String(50))
    email: Mapped[str] = mapped_column(String(320), unique=True)  # always in small letters
    password_hash: Mapped[str] = mapped_column(String(255))
    # Only then Gemini gets all notes of this user, to prepare them for questions.
    ask_my_notes: Mapped[bool] = mapped_column(default=False, server_default=false())
