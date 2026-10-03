"""merge heads

Revision ID: a4faa986a663
Revises: 0002, af2f275af76f
Create Date: 2026-10-03 16:31:41.520943

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a4faa986a663'
down_revision: Union[str, Sequence[str], None] = ('0002', 'af2f275af76f')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
