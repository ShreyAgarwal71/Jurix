"""Delete the answers stored before the support check (US-06-D, T-39)."""

from alembic import op

revision = "answers_support_check"
down_revision = "answers"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Every row of app.answers written before this migration passed only the existence check of
    # its citations (T-36), and a stored answer is returned unchanged; so the rows go, and the
    # next request for each retrieval generates its answer again, with the support check.
    op.execute("DELETE FROM app.answers")


def downgrade() -> None:
    # The deleted rows cannot be brought back; the table itself is unchanged.
    pass
