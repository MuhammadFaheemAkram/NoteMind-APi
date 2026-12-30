from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Identity,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

ACCOUNT = "account"


class Note(Base):
    """
    A note that is saved in an account. This is the original, and phones only have a copy to read.
    Also the notes of the evals, which belong to nobody, so no user can find them.
    """

    __tablename__ = "notes"
    __table_args__ = (
        # Two notes of the library can't have the same id either, although they have no user.
        UniqueConstraint("user_id", "device_id", "local_id", postgresql_nulls_not_distinct=True),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    # Empty for the notes of the evals: the learning notes ("library") and the made-up ones.
    user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Where it is from: "account", "library" or "evals". Before phase 9.6 also the id of a phone.
    device_id: Mapped[str] = mapped_column(String(36))
    # The id on the phone. Text, because Flutter uses numbers and the others use UUIDs.
    local_id: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text)
    # What was said, word for word, when the note was spoken. Only to look at: no AI reads it.
    transcript: Mapped[str | None] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String(64))
    # The phone's time, too. Empty for notes that are not saved in an account.
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))  # the phone's time
    # Empty while the note still has to be indexed: it is new, or its text has changed.
    indexed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
