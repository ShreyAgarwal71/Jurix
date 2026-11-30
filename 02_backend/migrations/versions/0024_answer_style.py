"""Add the answer style (T-141): users.answer_style, the setting, and answers.answer_style, the
style an answer was written in.

Every existing row gets 'detailed': Detailed is the style every answer had before the setting
existed (STYLE_LIMITS in app/services/generation.py). A column added with a constant default
needs no rewrite of the table and runs none of its row triggers (T-143, T-149, T-152).
"""

import sqlalchemy as sa
from alembic import op

revision = "answer_style"
down_revision = "feedback_152"
branch_labels = None
depends_on = None

TABLES = ("users", "answers")
VALID_STYLE = "answer_style IN ('detailed', 'simple')"


def upgrade() -> None:
    for table in TABLES:
        op.add_column(
            table,
            sa.Column(
                "answer_style", sa.String(length=16), server_default="detailed", nullable=False
            ),
            schema="app",
        )
        op.create_check_constraint("valid_answer_style", table, VALID_STYLE, schema="app")


def downgrade() -> None:
    for table in TABLES:
        op.drop_constraint("valid_answer_style", table, schema="app", type_="check")
        op.drop_column(table, "answer_style", schema="app")
