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

ACCOUNT = "account"  # not a UUID, so no phone can have this device id


class Note(Base):
    """
    A note that is saved in an account (device id "account"). This is the original, and phones
    only have a copy to read. The older rows with the id of a phone are the other way round.
    """

    __tablename__ = "notes"
    __table_args__ = (
        # Two notes of the library can't have the same id either, although they have no user.
        UniqueConstraint("user_id", "device_id", "local_id", postgresql_nulls_not_distinct=True),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    # Empty for notes that are not from an app: the library, and the made-up notes of the evals.
    user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # "account", or "library" for imported learning notes, or the UUID of a phone.
    device_id: Mapped[str] = mapped_column(String(36))
    # The id on the phone. Text, because Flutter uses numbers and the others use UUIDs.
    local_id: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String(64))
    # The phone's time, too. Empty for notes that are not saved in an account.
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))  # the phone's time
    # Empty while the note still has to be indexed: it is new, or its text has changed.
    indexed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
