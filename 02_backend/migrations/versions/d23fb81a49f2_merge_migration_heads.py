"""merge migration heads

Revision ID: d23fb81a49f2
Revises: extraction_review_state, corpus_runs_records_skipped
Create Date: 2026-10-14 23:36:28.742597

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd23fb81a49f2'
down_revision: Union[str, Sequence[str], None] = ('extraction_review_state', 'corpus_runs_records_skipped')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
