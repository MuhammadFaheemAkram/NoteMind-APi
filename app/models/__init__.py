"""All tables. Alembic only sees a model that is imported here."""

from app.models.base import Base
from app.models.note import Note

__all__ = ["Base", "Note"]
