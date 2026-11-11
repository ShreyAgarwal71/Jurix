"""Store what each run's text is current through, and label the runs made before (T-131).

The column holds a sentence fragment shown as "Current through <label>". Runs made before it
existed are labelled from what they recorded, by the rules of label_for_source and
case_law_label in app/ingestion/runs.py: a statute run from the release in its source_name, a
succeeded case-law run from the newest stored decision date. Runs they do not fit stay NULL.
"""

import sqlalchemy as sa
from alembic import op

revision = "corpus_runs_current_through"
down_revision = "corpus_runs_refresh"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("corpus_runs", sa.Column("current_through", sa.Text(), nullable=True), schema="law")
    op.execute(
        """
        UPDATE law.corpus_runs SET current_through = 'release point ' || split_part(source_name, ' ', 2)
         WHERE corpus_type = 'statute' AND source_name LIKE 'uscode.house.gov %'
           AND split_part(source_name, ' ', 2) <> '';
        """
    )
    op.execute(
        """
        UPDATE law.corpus_runs SET current_through = 'the ' || split_part(source_name, ' ', 2) || ' edition'
         WHERE corpus_type = 'statute' AND source_name LIKE 'iga.in.gov %'
           AND split_part(source_name, ' ', 2) <> '';
        """
    )
    op.execute(
        """
        UPDATE law.corpus_runs
           SET current_through = (SELECT to_char(max(decision_date), 'FMMonth FMDD, YYYY')
                                    FROM law.case_law_chunks) || ', the newest opinion''s date'
         WHERE corpus_type = 'case_law' AND status = 'succeeded'
           AND EXISTS (SELECT 1 FROM law.case_law_chunks);
        """
    )


def downgrade() -> None:
    op.drop_column("corpus_runs", "current_through", schema="law")
