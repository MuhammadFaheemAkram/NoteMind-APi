from datetime import datetime
from decimal import Decimal

from sqlalchemy import BigInteger, DateTime, Identity, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class LlmCall(Base):
    """One call to an AI model. Never what was said."""

    __tablename__ = "llm_calls"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    purpose: Mapped[str] = mapped_column(String(32))
    model: Mapped[str] = mapped_column(String(64))
    ended: Mapped[str] = mapped_column(String(16))  # done, stopped or failed
    input_tokens: Mapped[int | None]  # Gemini counts at the end, so empty for a stopped call
    output_tokens: Mapped[int | None]
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(12, 8))  # estimated without the tokens
    duration_ms: Mapped[int]
