"""Store each answer's validation report and the version of its checks (US-06-D, T-86)."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "answers_validation_report"
down_revision = "user_settings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Unlike 0010, no row is deleted: the contract says how an answer stored before the second
    # check is returned, so every existing row becomes "legacy", with no report.
    op.add_column(
        "answers",
        sa.Column("validation_report", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        schema="app",
    )
    op.add_column(
        "answers",
        sa.Column("validation_version", sa.String(32), server_default="legacy", nullable=False),
        schema="app",
    )


def downgrade() -> None:
    op.drop_column("answers", "validation_version", schema="app")
    op.drop_column("answers", "validation_report", schema="app")
