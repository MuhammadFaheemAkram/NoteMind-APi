from pgvector.sqlalchemy import Vector
from sqlalchemy import BigInteger, ForeignKey, Identity, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.ai.embeddings import DIMENSIONS
from app.models.base import Base


class NoteChunk(Base):
    """
    A piece of a note, with its place on the map of meanings. There is no index on `embedding`:
    for some thousand pieces PostgreSQL can compare them all, and an index would only guess.
    """

    __tablename__ = "note_chunks"
    __table_args__ = (UniqueConstraint("note_id", "position"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    note_id: Mapped[int] = mapped_column(ForeignKey("notes.id", ondelete="CASCADE"))
    position: Mapped[int]  # 0 is the start of the note
    text: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]] = mapped_column(Vector(DIMENSIONS))
    # Two models can't be compared, so we have to know which one made this.
    embedding_model: Mapped[str] = mapped_column(String(64))
