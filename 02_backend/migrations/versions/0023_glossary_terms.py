"""Create app.glossary_terms, the glossary's terms and definitions (T-137).

The rows are added by `python -m app.services.seed_glossary`, not here. The table holds no user
data, so it gets none of the write-fence triggers of T-143 and T-149.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "glossary_terms"
down_revision = "history_controls_149"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "glossary_terms",
        sa.Column("term", sa.String(length=80), nullable=False),
        sa.Column("definition", sa.Text(), nullable=False),
        sa.Column("see_also", JSONB(), server_default="[]", nullable=False),
        sa.PrimaryKeyConstraint("term"),
        schema="app",
    )
    # a term is unique ignoring case
    op.create_index(
        "uq_glossary_terms_term_lower",
        "glossary_terms",
        [sa.text("lower(term)")],
        unique=True,
        schema="app",
    )


def downgrade() -> None:
    op.drop_index("uq_glossary_terms_term_lower", table_name="glossary_terms", schema="app")
    op.drop_table("glossary_terms", schema="app")
