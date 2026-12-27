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


class Note(Base):
    """
    A copy of a note on a phone. The phone is the source of truth, so every row here can be
    deleted and uploaded again.
    """

    __tablename__ = "notes"
    __table_args__ = (
        # Two notes of the library can't have the same id either, although they have no user.
        UniqueConstraint("user_id", "device_id", "local_id", postgresql_nulls_not_distinct=True),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    # Empty for notes that are not from an app: the library, and the made-up notes of the evals.
    user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # A UUID from the first launch of the app, or "library" for imported learning notes.
    device_id: Mapped[str] = mapped_column(String(36))
    # The id on the phone. Text, because Flutter uses numbers and the others use UUIDs.
    local_id: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String(64))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))  # the phone's time
    # Empty while the note still has to be indexed: it is new, or its text has changed.
    indexed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
