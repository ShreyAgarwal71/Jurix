"""Merge extraction and retrieval migration histories

Revision ID: b95a2ba26544
Revises: extraction_review_state, corpus_runs_records_skipped
Create Date: 2026-10-15 00:19:10.783191

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b95a2ba26544'
down_revision: Union[str, Sequence[str], None] = ('extraction_review_state', 'corpus_runs_records_skipped')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
