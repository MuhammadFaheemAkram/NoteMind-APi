"""create notes

Revision ID: e01823e1cb38
Revises:
Create Date: 2026-12-27 00:36:20.656527

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "e01823e1cb38"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "notes",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("device_id", sa.String(length=36), nullable=False),
        sa.Column("local_id", sa.String(length=64), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("indexed_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notes")),
        sa.UniqueConstraint("device_id", "local_id", name=op.f("uq_notes_device_id_local_id")),
    )


def downgrade() -> None:
    op.drop_table("notes")
