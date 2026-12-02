"""US-05-H: private problem reports with stable reference numbers."""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from alembic import op

revision = "problem_reports_156"
down_revision = "answer_style"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "problem_reports",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "reference_number",
            sa.BigInteger(),
            sa.Identity(always=True),
            nullable=False,
            unique=True,
        ),
        sa.Column("user_id", sa.String(255), nullable=False),
        sa.Column("page_address", sa.String(2048), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("browser", sa.String(500), nullable=False),
        sa.Column("last_failure", postgresql.JSONB(none_as_null=True)),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="open"),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.clock_timestamp(),
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("status IN ('open', 'resolved')", name="problem_report_status"),
        sa.CheckConstraint(
            "length(trim(description)) BETWEEN 10 AND 2000", name="problem_report_description"
        ),
        sa.CheckConstraint(
            "(status = 'open' AND resolved_at IS NULL) OR (status = 'resolved' AND resolved_at IS NOT NULL)",
            name="problem_report_resolution",
        ),
        schema="app",
    )
    op.create_index(
        "problem_report_owner_order",
        "problem_reports",
        ["user_id", "received_at", "id"],
        schema="app",
    )
    op.execute("""
        CREATE TRIGGER account_write_fence BEFORE INSERT OR UPDATE ON app.problem_reports
        FOR EACH ROW EXECUTE FUNCTION app.guard_account_write('subject')
    """)


def downgrade():
    op.drop_table("problem_reports", schema="app")