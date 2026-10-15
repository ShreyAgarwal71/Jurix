"""join the two merge revisions of the extraction and retrieval heads

Revision ID: 6c20cf7abb71
Revises: b95a2ba26544, d23fb81a49f2
Create Date: 2026-10-15 01:11:06.886946

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "6c20cf7abb71"
down_revision: Union[str, Sequence[str], None] = ("b95a2ba26544", "d23fb81a49f2")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
