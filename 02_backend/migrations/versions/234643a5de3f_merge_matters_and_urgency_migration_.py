"""Merge the matters and document/urgency migration histories.

Both parent branches must be applied before this revision. The merge changes
only Alembic revision tracking; it does not alter tables or existing records.
"""

revision: str = "234643a5de3f"
down_revision: tuple[str, str] = ("1480a232fb98", "da401dc8890b")
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Join both applied branches without changing the schema."""
    pass


def downgrade() -> None:
    """Restore the two parent revision markers without changing the schema."""
    pass
