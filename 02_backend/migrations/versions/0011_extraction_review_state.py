"""Track extracted candidates and revisions of confirmed facts."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "extraction_review_state"
down_revision = "answers_support_check"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "research_queries", sa.Column("extracted_facts", JSONB(), nullable=True), schema="app"
    )
    op.add_column(
        "research_queries",
        sa.Column("facts_revision", sa.Integer(), server_default="0", nullable=False),
        schema="app",
    )
    # Preserve previously confirmed work and translate its old ID field to the contract name.
    op.execute("""
        UPDATE app.research_queries q
        SET confirmed_facts = (
            SELECT jsonb_agg(jsonb_build_object('fact_id', COALESCE(f->'fact_id', f->'id'), 'text', f->'text'))
            FROM jsonb_array_elements(q.confirmed_facts) f
        ), facts_revision = 1
        WHERE facts_status = 'confirmed' AND jsonb_array_length(confirmed_facts) > 0
    """)
    op.execute(
        "UPDATE app.research_queries SET extracted_facts = confirmed_facts WHERE facts_status = 'confirmed'"
    )


def downgrade() -> None:
    op.execute("""
        UPDATE app.research_queries q
        SET confirmed_facts = (
            SELECT jsonb_agg(jsonb_build_object('id', f->'fact_id', 'text', f->'text'))
            FROM jsonb_array_elements(q.confirmed_facts) f
        ) WHERE confirmed_facts IS NOT NULL
    """)
    op.drop_column("research_queries", "facts_revision", schema="app")
    op.drop_column("research_queries", "extracted_facts", schema="app")
