"""create documents table

Revision ID: 91f1bfd26a20
Revises: 6c20cf7abb71
Create Date: 2026-10-24 15:06:23.399163

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '91f1bfd26a20'
down_revision: Union[str, Sequence[str], None] = '6c20cf7abb71'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create storage for uploaded and pasted documents."""
    op.create_table(
        "documents",
        sa.Column("id", sa.String(64), nullable=False),
        sa.Column("user_id", sa.String(255), nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("format", sa.String(16), nullable=False),
        sa.Column("file_name", sa.String(255), nullable=True),
        sa.Column("size_bytes", sa.Integer(), nullable=True),
        sa.Column("character_count", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column(
            "status",
            sa.String(16),
            nullable=False,
            server_default="ready",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "kind IN ('upload', 'paste')",
            name="document_valid_kind",
        ),
        sa.CheckConstraint(
            "format IN ('pdf', 'docx', 'txt', 'text')",
            name="document_valid_format",
        ),
        sa.CheckConstraint(
            "status = 'ready'",
            name="document_valid_status",
        ),
        sa.CheckConstraint(
            "length(trim(title)) BETWEEN 1 AND 120",
            name="document_title_length",
        ),
        sa.CheckConstraint(
            "character_count > 0 AND character_count = length(text)",
            name="document_character_count",
        ),
        sa.CheckConstraint(
            """
            (
                kind = 'upload'
                AND format IN ('pdf', 'docx', 'txt')
                AND file_name IS NOT NULL
                AND size_bytes IS NOT NULL
                AND size_bytes BETWEEN 1 AND 20000000
            )
            OR
            (
                kind = 'paste'
                AND format = 'text'
                AND file_name IS NULL
                AND size_bytes IS NULL
                AND character_count <= 100000
            )
            """,
            name="document_valid_input_metadata",
        ),
        schema="app",
    )

    op.create_index(
        "ix_app_documents_user_id",
        "documents",
        ["user_id"],
        unique=False,
        schema="app",
    )


def downgrade() -> None:
    """Remove document storage."""
    op.drop_index(
        "ix_app_documents_user_id",
        table_name="documents",
        schema="app",
    )
    op.drop_table("documents", schema="app")


