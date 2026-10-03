"""Create user-owned research intakes.

Revision ID: intake_0002
Revises: 0001
"""

from alembic import op
import sqlalchemy as sa

revision = "intake_0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "research_queries",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("user_id", sa.String(255), nullable=False),
        sa.Column("jurisdiction", sa.String(16), nullable=False),
        sa.Column("issue_category", sa.String(32), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("facts_status", sa.String(32), nullable=False, server_default="not_extracted"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("jurisdiction IN ('US-IN', 'US-FED')", name="valid_jurisdiction"),
        sa.CheckConstraint(
            "issue_category IN ('housing', 'employment', 'contracts', 'other')",
            name="valid_issue_category",
        ),
        sa.CheckConstraint("length(description) BETWEEN 20 AND 2000", name="description_length"),
        schema="app",
    )
    op.create_index(
        "ix_app_research_queries_user_id", "research_queries", ["user_id"], schema="app"
    )


def downgrade() -> None:
    op.drop_index("ix_app_research_queries_user_id", table_name="research_queries", schema="app")
    op.drop_table("research_queries", schema="app")
