"""Store intake clarification questions and update time.

The cannot-answer branch may already have created these shared columns.
"""

from alembic import op

revision = "1a087ceb7dcf"
down_revision = "d00f186b1eed"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE app.research_queries "
        "ADD COLUMN IF NOT EXISTS clarifying_questions "
        "JSONB NOT NULL DEFAULT '[]'::jsonb"
    )

    op.execute(
        "ALTER TABLE app.research_queries "
        "ADD COLUMN IF NOT EXISTS updated_at "
        "TIMESTAMPTZ NOT NULL DEFAULT now()"
    )


def downgrade() -> None:
    # Preserve shared columns if the cannot-answer branch remains installed.
    if "research_navigation" not in op.get_context().get_current_heads():
        op.execute(
            "ALTER TABLE app.research_queries "
            "DROP COLUMN IF EXISTS updated_at"
        )

        op.execute(
            "ALTER TABLE app.research_queries "
            "DROP COLUMN IF EXISTS clarifying_questions"
        )