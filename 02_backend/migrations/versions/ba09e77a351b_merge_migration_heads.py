"""merge migration heads

Revision ID: ba09e77a351b
Revises: research_navigation, 1a087ceb7dcf
Create Date: 2026-11-05 11:35:52.660271

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'ba09e77a351b'
down_revision: Union[str, Sequence[str], None] = ('research_navigation', '1a087ceb7dcf')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
