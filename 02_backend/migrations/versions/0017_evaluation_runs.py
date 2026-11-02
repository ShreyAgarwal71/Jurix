"""Store evaluation runs, one per run of `python -m app.eval` (US-07-H, T-90).

One row per run (app/models/evaluation_run.py): its status, the commit it ran on, its scores,
the evidence of every case and its Markdown report. The check keeps the contract's three
statuses (section 18), and the index serves GET /admin/evaluation, which lists the runs newest
first.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "evaluation_runs"
down_revision = "clause_explanations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "evaluation_runs",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("git_commit", sa.String(length=40), nullable=True),
        sa.Column("working_tree_dirty", sa.Boolean(), nullable=False),
        sa.Column("suite_version", sa.String(length=32), nullable=False),
        sa.Column("summary", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("detail", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("error", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("report_markdown", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "status IN ('running', 'completed', 'failed')", name="evaluation_run_status"
        ),
        schema="app",
    )
    op.create_index(
        "ix_app_evaluation_runs_created_at",
        "evaluation_runs",
        ["created_at"],
        unique=False,
        schema="app",
    )


def downgrade() -> None:
    op.drop_index("ix_app_evaluation_runs_created_at", table_name="evaluation_runs", schema="app")
    op.drop_table("evaluation_runs", schema="app")
