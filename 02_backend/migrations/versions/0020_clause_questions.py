"""Store clause questions and their answers (US-07-E, T-127).

One row per question a user asked about a clause of their document
(app/models/clause_question.py). The four checks repeat the story's rules: a question of 5 to
500 characters, one of the two scopes, one of the two statuses, and at most 150 words, with words
exactly when the question was answered. Deleting the document or the clause deletes its
questions.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "clause_questions"
down_revision = "ba09e77a351b"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "clause_questions",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.String(length=255), nullable=False),
        sa.Column("document_id", sa.String(length=64), nullable=False),
        sa.Column("clause_id", sa.String(length=64), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("jurisdiction", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column(
            "sentences",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
        sa.Column("word_count", sa.Integer(), nullable=False),
        sa.Column("validation_report", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "available_sources",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["document_id"], ["app.documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["clause_id"], ["app.clauses.id"], ondelete="CASCADE"),
        sa.CheckConstraint(
            "length(question) BETWEEN 5 AND 500", name="clause_question_question_length"
        ),
        sa.CheckConstraint(
            "jurisdiction IN ('US-IN', 'US-FED')", name="clause_question_valid_jurisdiction"
        ),
        sa.CheckConstraint(
            "status IN ('answered', 'no_answer')", name="clause_question_valid_status"
        ),
        sa.CheckConstraint(
            "word_count BETWEEN 0 AND 150 AND (word_count > 0) = (status = 'answered')",
            name="clause_question_word_count",
        ),
        schema="app",
    )
    op.create_index(
        "ix_app_clause_questions_user_id",
        "clause_questions",
        ["user_id"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_app_clause_questions_document_id",
        "clause_questions",
        ["document_id"],
        unique=False,
        schema="app",
    )
    # Deleting a clause deletes its questions, and the database finds them by clause_id.
    op.create_index(
        "ix_app_clause_questions_clause_id",
        "clause_questions",
        ["clause_id"],
        unique=False,
        schema="app",
    )


def downgrade() -> None:
    op.drop_index("ix_app_clause_questions_clause_id", table_name="clause_questions", schema="app")
    op.drop_index(
        "ix_app_clause_questions_document_id", table_name="clause_questions", schema="app"
    )
    op.drop_index("ix_app_clause_questions_user_id", table_name="clause_questions", schema="app")
    op.drop_table("clause_questions", schema="app")
