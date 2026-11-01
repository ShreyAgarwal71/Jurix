"""Store clause explanations, one per clause (US-03-E, T-72).

One row per accepted explanation (app/models/clause_explanation.py). The unique constraint keeps
one explanation per clause, and the two checks repeat the rules every stored explanation passed:
at most 60 words, and no flag of the advice check. Deleting a clause or its document deletes its
explanation.
"""

import sqlalchemy as sa
from alembic import op

revision = "clause_explanations"
down_revision = "11c5191aa162"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "clause_explanations",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("clause_id", sa.String(length=64), nullable=False),
        sa.Column("document_id", sa.String(length=64), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("word_count", sa.Integer(), nullable=False),
        sa.Column("advice_check", sa.String(length=16), nullable=False),
        sa.Column("job_id", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["clause_id"], ["app.clauses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["document_id"], ["app.documents.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("clause_id", name="clause_explanation_one_per_clause"),
        sa.CheckConstraint("word_count BETWEEN 1 AND 60", name="clause_explanation_word_limit"),
        sa.CheckConstraint(
            "advice_check = 'not_flagged'", name="clause_explanation_advice_check"
        ),
        schema="app",
    )
    op.create_index(
        "ix_app_clause_explanations_document_id",
        "clause_explanations",
        ["document_id"],
        unique=False,
        schema="app",
    )


def downgrade() -> None:
    op.drop_index(
        "ix_app_clause_explanations_document_id", table_name="clause_explanations", schema="app"
    )
    op.drop_table("clause_explanations", schema="app")
