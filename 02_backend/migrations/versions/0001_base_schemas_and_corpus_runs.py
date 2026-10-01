"""base: pgvector, app/law schemas, corpus_runs

Revision ID: 0001
Revises:
Create Date: 2026-10-01

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("CREATE SCHEMA IF NOT EXISTS app")
    op.execute("CREATE SCHEMA IF NOT EXISTS law")

    op.create_table(
        "corpus_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("corpus_type", sa.String(length=32), nullable=False),
        sa.Column("source_name", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("records_added", sa.Integer(), nullable=False),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        schema="law",
    )


def downgrade() -> None:
    op.drop_table("corpus_runs", schema="law")
    op.execute("DROP SCHEMA IF EXISTS law")
    op.execute("DROP SCHEMA IF EXISTS app")
    op.execute("DROP EXTENSION IF EXISTS vector")
