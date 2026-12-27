from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Question(Base):
    """
    A question to all notes, with its answer, so that a thumbs down shows what to improve. It
    has the text of notes in it, so it is deleted together with them.
    """

    __tablename__ = "questions"

    # Not a number: after a rebuild those start again, and an old thumb would hit a new question.
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    user_id: Mapped[UUID | None] = mapped_column(  # empty when a script has asked
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    device_id: Mapped[str] = mapped_column(String(36))
    question: Mapped[str] = mapped_column(Text)
    # What a follow-up became, such as "How much is the battery online?". Often the same.
    full_question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text)
    # All notes that the AI got: [1] is the first. Not the pieces, which change with every edit.
    source_note_ids: Mapped[list[int]] = mapped_column(ARRAY(BigInteger))
    rating: Mapped[str | None] = mapped_column(String(8))  # up or down
