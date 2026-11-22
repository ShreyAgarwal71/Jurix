"""Merge law lookups and account deletion

Revision ID: bbd7acb44d84
Revises: 65ebd85dd978, account_deletion_143
Create Date: 2026-11-20 11:24:22.072033

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "bbd7acb44d84"
down_revision: str | Sequence[str] | None = ("65ebd85dd978", "account_deletion_143")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute(
        "CREATE TRIGGER account_write_fence BEFORE INSERT OR UPDATE ON app.clause_law_lookups "
        "FOR EACH ROW EXECUTE FUNCTION app.guard_account_write('clause')"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("DROP TRIGGER account_write_fence ON app.clause_law_lookups")
