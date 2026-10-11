"""Store user-reviewed facts on the research request."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "confirmed_intake_facts"
down_revision = "case_law_jurisdiction_codes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "research_queries",
        sa.Column("confirmed_facts", postgresql.JSONB(), nullable=True),
        schema="app",
    )


def downgrade() -> None:
    op.drop_column("research_queries", "confirmed_facts", schema="app")
