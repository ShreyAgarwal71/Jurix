"""add research urgency fields

Revision ID: da401dc8890b
Revises: 91f1bfd26a20
Create Date: 2026-10-25 14:49:11.191091

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'da401dc8890b'
down_revision: Union[str, Sequence[str], None] = '91f1bfd26a20'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "research_queries",
        sa.Column(
            "urgency_flags",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        schema="app",
    )

    op.add_column(
        "research_queries",
        sa.Column(
            "urgency_dismissed",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        schema="app",
    )


def downgrade() -> None:
    op.drop_column(
        "research_queries",
        "urgency_dismissed",
        schema="app",
    )

    op.drop_column(
        "research_queries",
        "urgency_flags",
        schema="app",
    )
