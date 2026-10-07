"""add user role

Revision ID: 26a8cbd8d233
Revises: statute_chunks_text_search
Create Date: 2026-10-06 16:18:07.273097

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '26a8cbd8d233'
down_revision: Union[str, Sequence[str], None] = 'statute_chunks_text_search'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "role",
            sa.String(length=20),
            nullable=False,
            server_default="user",
        ),
        schema="app",
    )


def downgrade() -> None:
   op.drop_column(
        "users",
        "role",
        schema="app",
    )