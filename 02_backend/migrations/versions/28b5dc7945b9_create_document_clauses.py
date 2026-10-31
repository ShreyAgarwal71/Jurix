"""create document clauses

Revision ID: 28b5dc7945b9
Revises: 234643a5de3f
Create Date: 2026-10-30 21:15:41.481355

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '28b5dc7945b9'
down_revision: Union[str, Sequence[str], None] = '234643a5de3f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create stable clause storage."""
    op.create_table(
        "clauses",
        sa.Column("id", sa.String(64), nullable=False),
        sa.Column("document_id", sa.String(64), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("heading", sa.Text(), nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("start_char", sa.Integer(), nullable=False),
        sa.Column("end_char", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["app.documents.id"],
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "document_id",
            "position",
            name="clause_unique_document_position",
        ),
        sa.CheckConstraint(
            "position >= 1",
            name="clause_positive_position",
        ),
        sa.CheckConstraint(
            "start_char >= 0 AND end_char > start_char",
            name="clause_valid_range",
        ),
        sa.CheckConstraint(
            "length(text) = end_char - start_char",
            name="clause_text_matches_range_length",
        ),
        schema="app",
    )


def downgrade() -> None:
    """Remove clause storage."""
    op.drop_table("clauses", schema="app")
