"""Store model jobs, which GET /operations/{job_id} reports (T-100).

One row per job (app/models/operation.py). The partial unique index one_active_job keeps the
contract's "at most one active job" per user, operation and resource.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "operations"
down_revision = "answers_validation_report"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "operations",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.String(length=255), nullable=False),
        sa.Column("operation", sa.String(length=32), nullable=False),
        sa.Column("resource_id", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("completed", sa.Integer(), nullable=True),
        sa.Column("total", sa.Integer(), nullable=True),
        sa.Column("unit", sa.String(length=16), nullable=True),
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("error", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "operation IN ('extract_facts', 'generate_answer', 'explain_document', 'evaluation')",
            name="operation_valid_operation",
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'failed')",
            name="operation_valid_status",
        ),
        sa.CheckConstraint(
            "unit IS NULL OR unit IN ('clauses', 'cases')",
            name="operation_valid_unit",
        ),
        sa.CheckConstraint(
            "(completed IS NULL AND total IS NULL AND unit IS NULL) OR "
            "(completed IS NOT NULL AND total IS NOT NULL AND unit IS NOT NULL "
            "AND completed BETWEEN 0 AND total)",
            name="operation_valid_progress",
        ),
        schema="app",
    )
    op.create_index(
        "one_active_job",
        "operations",
        ["user_id", "operation", "resource_id"],
        unique=True,
        schema="app",
        postgresql_where=sa.text("status IN ('queued', 'running')"),
    )


def downgrade() -> None:
    op.drop_index("one_active_job", table_name="operations", schema="app")
    op.drop_table("operations", schema="app")
