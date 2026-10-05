"""statute_chunks: full-text index for keyword search

Revision ID: statute_chunks_text_search
Revises: statute_jurisdiction_codes
Create Date: 2026-10-05

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "statute_chunks_text_search"
down_revision: Union[str, Sequence[str], None] = "statute_jurisdiction_codes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Keyword search must use this exact expression to hit the index. It is the one that
    # ix_case_law_chunks_text_search indexes too, so one query form serves both chunk tables.
    # Unlike the vector index in migration 0005, this build needs no memory settings:
    # PostgreSQL 17 builds a GIN index in one process and does not use /dev/shm.
    op.create_index(
        "ix_statute_chunks_text_search",
        "statute_chunks",
        [sa.text("to_tsvector('english', text)")],
        schema="law",
        postgresql_using="gin",
    )
    # Collect statistics for the indexed expression now. Nothing else would: no row changed.
    op.execute("ANALYZE law.statute_chunks")


def downgrade() -> None:
    op.drop_index("ix_statute_chunks_text_search", table_name="statute_chunks", schema="law")
