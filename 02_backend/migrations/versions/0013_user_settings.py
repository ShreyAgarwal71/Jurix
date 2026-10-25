"""Store each user's settings on app.users (US-04-A, T-75)."""

import sqlalchemy as sa
from alembic import op

revision = "user_settings"
down_revision = "234643a5de3f"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("display_name", sa.String(80), nullable=True), schema="app")
    op.add_column(
        "users", sa.Column("default_jurisdiction", sa.String(16), nullable=True), schema="app"
    )
    op.add_column(
        "users",
        sa.Column("theme", sa.String(16), server_default="system", nullable=False),
        schema="app",
    )
    op.add_column(
        "users",
        sa.Column("walkthrough_seen", sa.Boolean(), server_default=sa.false(), nullable=False),
        schema="app",
    )
    op.create_check_constraint(
        "valid_default_jurisdiction",
        "users",
        "default_jurisdiction IN ('US-IN', 'US-FED')",
        schema="app",
    )
    op.create_check_constraint(
        "valid_theme", "users", "theme IN ('light', 'dark', 'system')", schema="app"
    )
    op.create_check_constraint(
        "display_name_not_blank", "users", "length(trim(display_name)) > 0", schema="app"
    )


def downgrade() -> None:
    op.drop_column("users", "walkthrough_seen", schema="app")
    op.drop_column("users", "theme", schema="app")
    op.drop_column("users", "default_jurisdiction", schema="app")
    op.drop_column("users", "display_name", schema="app")
