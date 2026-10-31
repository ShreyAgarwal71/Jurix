"""Join clause storage and operations/settings migration histories.

No schema or data changes: both parent histories must be applied first.
"""

revision: str = "66ffd80a4e8c"
down_revision: tuple[str, str] = ("operations", "28b5dc7945b9")
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Join the applied parent revision markers."""
    pass


def downgrade() -> None:
    """Restore parent markers without changing their tables."""
    pass
