"""statute_chunks: store jurisdictions as the API contract spells them

Revision ID: statute_jurisdiction_codes
Revises: onboarding_case_law_merge
Create Date: 2026-10-04

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "statute_jurisdiction_codes"
down_revision: Union[str, Sequence[str], None] = "onboarding_case_law_merge"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Old value -> the API contract's value, the same codes as app.schemas.intake.Jurisdiction.
CONTRACT_CODES = {"US": "US-FED", "IN": "US-IN"}


def upgrade() -> None:
    rename_jurisdictions(CONTRACT_CODES)


def downgrade() -> None:
    rename_jurisdictions({new: old for old, new in CONTRACT_CODES.items()})


def rename_jurisdictions(renames: dict[str, str]) -> None:
    """Rewrite statute_chunks.jurisdiction, building the vector index once instead of row by row.

    Every row changes. With the HNSW index in place, each changed row would be added to it again
    one at a time, which is far slower than one build and leaves the old entries behind. So the
    index is dropped, the rows are updated, and the index is built again.
    """
    op.drop_index("ix_statute_chunks_embedding", table_name="statute_chunks", schema="law")

    update = sa.text("UPDATE law.statute_chunks SET jurisdiction = :new WHERE jurisdiction = :old")
    for old, new in renames.items():
        op.execute(update.bindparams(old=old, new=new))

    # Build the graph in this session's own memory. The default 64 MB is too small for a full
    # corpus, and parallel workers would share it through /dev/shm, which is 64 MB in Docker.
    op.execute("SET LOCAL maintenance_work_mem = '1GB'")
    op.execute("SET LOCAL max_parallel_maintenance_workers = 0")
    op.create_index(
        "ix_statute_chunks_embedding",
        "statute_chunks",
        ["embedding"],
        schema="law",
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )
