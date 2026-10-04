"""Add versioned research terms and acceptance records.

Revision ID: onboarding_terms
Revises: intake_team_merge
"""

from alembic import op
import sqlalchemy as sa

revision = "onboarding_terms"
down_revision = "intake_team_merge"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "terms_versions",
        sa.Column("version", sa.String(32), primary_key=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("is_current", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column(
            "published_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        schema="app",
    )
    op.create_index(
        "one_current_terms_version",
        "terms_versions",
        ["is_current"],
        unique=True,
        schema="app",
        postgresql_where=sa.text("is_current = true"),
    )
    op.create_table(
        "terms_acceptances",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("app.users.id"), nullable=False),
        sa.Column(
            "terms_version",
            sa.String(32),
            sa.ForeignKey("app.terms_versions.version"),
            nullable=False,
        ),
        sa.Column(
            "accepted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("user_id", "terms_version", name="one_acceptance_per_version"),
        schema="app",
    )
    op.execute(
        sa.text("""INSERT INTO app.terms_versions (version, content, is_current)
        VALUES ('2026-10-04', 'Jurix provides legal research and plain-language explanations, not legal advice. It does not recommend a legal course of action or replace a licensed attorney. Sources may be incomplete or outdated. Jurix does not verify whether cited cases have been overruled or superseded. Review the original sources before relying on an explanation.', true)""")
    )


def downgrade() -> None:
    op.drop_table("terms_acceptances", schema="app")
    op.drop_index("one_current_terms_version", table_name="terms_versions", schema="app")
    op.drop_table("terms_versions", schema="app")
