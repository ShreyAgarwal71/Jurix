"""Preserve sources for cannot-answer responses (T-96)."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "answer_available_sources"
down_revision = "evaluation_runs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "answers",
        sa.Column(
            "available_sources",
            postgresql.JSONB(),
            nullable=False,
            server_default="[]",
        ),
        schema="app",
    )

    # Recover evidence only from a matching owned snapshot.
    # Historical answers without one retain an empty array.
    op.execute(
        sa.text(
            """
            UPDATE app.answers AS a
            SET available_sources = r.hits
            FROM app.retrievals AS r
            WHERE a.status = 'insufficient_support'
              AND r.id = a.retrieval_id
              AND r.query_id = a.query_id
              AND r.user_id = a.user_id
              AND r.facts_revision = a.facts_revision
            """
        )
    )


def downgrade() -> None:
    op.drop_column(
        "answers",
        "available_sources",
        schema="app",
    )