"""Count the documents each ingestion run skipped (US-01-D, acceptance criterion 2).

The default is 0, so existing rows and any code that doesn't set it keep working unchanged.
"""

import sqlalchemy as sa
from alembic import op

revision = "corpus_runs_records_skipped"
down_revision = "retrievals"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "corpus_runs",
        sa.Column("records_skipped", sa.Integer(), server_default="0", nullable=False),
        schema="law",
    )


def downgrade() -> None:
    op.drop_column("corpus_runs", "records_skipped", schema="law")
