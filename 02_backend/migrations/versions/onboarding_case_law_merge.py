"""Join onboarding terms and case-law ingestion migrations.

Revision ID: onboarding_case_law_merge
Revises: onboarding_terms, case_law_chunks
"""

revision = "onboarding_case_law_merge"
down_revision = ("onboarding_terms", "case_law_chunks")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
