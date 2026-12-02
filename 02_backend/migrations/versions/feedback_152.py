"""Feedback with unique votes, private-write fencing and target deletion cleanup."""

import sqlalchemy as sa
from alembic import op

revision = "feedback_152"
down_revision = "glossary_terms"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "feedback",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "user_id",
            sa.String(255),
            nullable=False,
            index=True,
        ),
        sa.Column("target_type", sa.String(16), nullable=False),
        sa.Column(
            "target_id",
            sa.String(64),
            nullable=False,
            index=True,
        ),
        sa.Column("rating", sa.String(4), nullable=False),
        sa.Column("reason", sa.String(40)),
        sa.Column("comment", sa.Text()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "user_id",
            "target_type",
            "target_id",
            name="feedback_one_per_target",
        ),
        sa.CheckConstraint(
            "target_type IN ('answer', 'explanation')",
            name="feedback_target_type",
        ),
        sa.CheckConstraint(
            "rating IN ('up', 'down')",
            name="feedback_rating",
        ),
        sa.CheckConstraint(
            "(rating = 'up' AND reason IS NULL AND comment IS NULL) OR "
            "(rating = 'down' AND reason IS NOT NULL AND reason IN "
            "('wrong_or_outdated_law', 'hard_to_understand', "
            "'missing_something_important', 'not_about_my_situation', 'other'))",
            name="feedback_reason",
        ),
        sa.CheckConstraint(
            "comment IS NULL OR length(comment) <= 500",
            name="feedback_comment_length",
        ),
        schema="app",
    )

    op.execute("""
        CREATE TRIGGER account_write_fence
        BEFORE INSERT OR UPDATE ON app.feedback
        FOR EACH ROW
        EXECUTE FUNCTION app.guard_account_write('subject');

        CREATE FUNCTION app.cleanup_target_feedback()
        RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            DELETE FROM app.feedback
            WHERE target_id = OLD.id
              AND target_type = CASE
                    WHEN TG_TABLE_NAME = 'clause_explanations'
                    THEN 'explanation'
                    ELSE 'answer'
                  END;
            RETURN OLD;
        END $$;

        CREATE TRIGGER feedback_answer_cleanup
        AFTER DELETE ON app.answers
        FOR EACH ROW
        EXECUTE FUNCTION app.cleanup_target_feedback();

        CREATE TRIGGER feedback_clause_answer_cleanup
        AFTER DELETE ON app.clause_questions
        FOR EACH ROW
        EXECUTE FUNCTION app.cleanup_target_feedback();

        CREATE TRIGGER feedback_explanation_cleanup
        AFTER DELETE ON app.clause_explanations
        FOR EACH ROW
        EXECUTE FUNCTION app.cleanup_target_feedback();
    """)


def downgrade():
    for table, name in [
        ("answers", "feedback_answer_cleanup"),
        ("clause_questions", "feedback_clause_answer_cleanup"),
        ("clause_explanations", "feedback_explanation_cleanup"),
    ]:
        op.execute(f"DROP TRIGGER {name} ON app.{table}")

    op.execute("DROP FUNCTION app.cleanup_target_feedback()")
    op.drop_table("feedback", schema="app")