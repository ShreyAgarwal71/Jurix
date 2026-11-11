"""Record what each refresh changed, and why a failed run failed (T-130, US-03-D).

Three nullable columns on law.corpus_runs: existing runs did not count sections, so NULL is the
honest value for them, and a run that did not fail has no error.
"""

import sqlalchemy as sa
from alembic import op

revision = "corpus_runs_refresh"
down_revision = "clause_questions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "corpus_runs", sa.Column("sections_added", sa.Integer(), nullable=True), schema="law"
    )
    op.add_column(
        "corpus_runs", sa.Column("sections_removed", sa.Integer(), nullable=True), schema="law"
    )
    op.add_column("corpus_runs", sa.Column("error", sa.Text(), nullable=True), schema="law")


def downgrade() -> None:
    op.drop_column("corpus_runs", "error", schema="law")
    op.drop_column("corpus_runs", "sections_removed", schema="law")
    op.drop_column("corpus_runs", "sections_added", schema="law")
