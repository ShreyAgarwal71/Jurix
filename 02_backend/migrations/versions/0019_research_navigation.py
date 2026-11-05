"""Persist research review state and broadening provenance (T-97)."""

import sqlalchemy as sa
from alembic import op

revision = "research_navigation"
down_revision = "answer_available_sources"
branch_labels = None
depends_on = None


def upgrade():
    # Shrey's migration 1a087ceb7dcf adds the same two shared columns, and Alembic may apply
    # either branch first on its way to the merge revision ba09e77a351b, so each add is
    # skipped when the column already exists (the definitions match).
    op.execute(
        "ALTER TABLE app.research_queries "
        "ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT now()"
    )
    op.execute("UPDATE app.research_queries SET updated_at = created_at")

    op.execute(
        "ALTER TABLE app.research_queries "
        "ADD COLUMN IF NOT EXISTS clarifying_questions JSONB NOT NULL DEFAULT '[]'::jsonb"
    )

    op.add_column(
        "research_queries",
        sa.Column("broadened_from_query_id", sa.String(64), nullable=True),
        schema="app",
    )

    op.create_foreign_key(
        "research_queries_broadened_from_fkey",
        "research_queries",
        "research_queries",
        ["broadened_from_query_id"],
        ["id"],
        source_schema="app",
        referent_schema="app",
        ondelete="SET NULL",
    )

    op.create_index(
        "ix_app_research_queries_broadened_from_query_id",
        "research_queries",
        ["broadened_from_query_id"],
        schema="app",
    )


def downgrade():
    op.drop_index(
        "ix_app_research_queries_broadened_from_query_id",
        table_name="research_queries",
        schema="app",
    )

    op.drop_constraint(
        "research_queries_broadened_from_fkey",
        "research_queries",
        schema="app",
        type_="foreignkey",
    )

    for name in [
        "broadened_from_query_id",
        "clarifying_questions",
        "updated_at",
    ]:
        op.drop_column("research_queries", name, schema="app")
