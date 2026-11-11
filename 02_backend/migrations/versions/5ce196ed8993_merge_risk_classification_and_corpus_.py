"""Merge risk classification and corpus refresh migrations

Revision ID: 5ce196ed8993
Revises: 719462d62206, corpus_runs_current_through
Create Date: 2026-11-11 14:41:38.076954

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '5ce196ed8993'
down_revision: Union[str, Sequence[str], None] = ('719462d62206', 'corpus_runs_current_through')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
