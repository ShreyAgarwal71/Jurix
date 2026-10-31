"""Store source geometry and clause hierarchy without reprocessing existing records."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "7ded529bfb36"
down_revision = "66ffd80a4e8c"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("documents", sa.Column("extraction_layout", postgresql.JSONB(), nullable=True), schema="app")
    op.add_column("clauses", sa.Column("structure", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")), schema="app")


def downgrade():
    op.drop_column("clauses", "structure", schema="app")
    op.drop_column("documents", "extraction_layout", schema="app")
