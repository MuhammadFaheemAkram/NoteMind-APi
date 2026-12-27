"""add accounts

Revision ID: 3a39e246c1b2
Revises: ea51bcbb4c3f
Create Date: 2026-12-27 23:49:57.430567

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "3a39e246c1b2"
down_revision: str | Sequence[str] | None = "ea51bcbb4c3f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
    )
    op.create_table(
        "refresh_tokens",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("family_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_refresh_tokens_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_refresh_tokens")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_refresh_tokens_token_hash")),
    )
    op.create_index(
        op.f("ix_refresh_tokens_family_id"), "refresh_tokens", ["family_id"], unique=False
    )
    op.create_index(op.f("ix_refresh_tokens_user_id"), "refresh_tokens", ["user_id"], unique=False)
    op.add_column("notes", sa.Column("user_id", sa.Uuid(), nullable=True))
    op.drop_constraint(op.f("uq_notes_device_id_local_id"), "notes", type_="unique")
    op.create_unique_constraint(
        op.f("uq_notes_user_id_device_id_local_id"),
        "notes",
        ["user_id", "device_id", "local_id"],
        postgresql_nulls_not_distinct=True,
    )
    op.create_foreign_key(
        op.f("fk_notes_user_id_users"), "notes", "users", ["user_id"], ["id"], ondelete="CASCADE"
    )
    op.add_column("questions", sa.Column("user_id", sa.Uuid(), nullable=True))
    op.create_index(op.f("ix_questions_user_id"), "questions", ["user_id"], unique=False)
    op.create_foreign_key(
        op.f("fk_questions_user_id_users"),
        "questions",
        "users",
        ["user_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    # Without users, two of them could have the same note id. The phones send their copy again.
    op.execute("DELETE FROM questions WHERE user_id IS NOT NULL")
    op.execute("DELETE FROM notes WHERE user_id IS NOT NULL")
    op.drop_constraint(op.f("fk_questions_user_id_users"), "questions", type_="foreignkey")
    op.drop_index(op.f("ix_questions_user_id"), table_name="questions")
    op.drop_column("questions", "user_id")
    op.drop_constraint(op.f("fk_notes_user_id_users"), "notes", type_="foreignkey")
    op.drop_constraint(op.f("uq_notes_user_id_device_id_local_id"), "notes", type_="unique")
    op.create_unique_constraint(
        op.f("uq_notes_device_id_local_id"),
        "notes",
        ["device_id", "local_id"],
        postgresql_nulls_not_distinct=False,
    )
    op.drop_column("notes", "user_id")
    op.drop_index(op.f("ix_refresh_tokens_user_id"), table_name="refresh_tokens")
    op.drop_index(op.f("ix_refresh_tokens_family_id"), table_name="refresh_tokens")
    op.drop_table("refresh_tokens")
    op.drop_table("users")
