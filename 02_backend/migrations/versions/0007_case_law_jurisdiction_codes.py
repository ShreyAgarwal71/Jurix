"""case_law_chunks: store jurisdictions as the API contract spells them

Revision ID: case_law_jurisdiction_codes
Revises: 26a8cbd8d233
Create Date: 2026-10-11

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "case_law_jurisdiction_codes"
down_revision: Union[str, Sequence[str], None] = "26a8cbd8d233"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Old value -> the API contract's value, the same codes as statute_chunks (migration 0005) and
# app.schemas.intake.Jurisdiction. Only "IN" is listed: the case-law ingestion only ever wrote
# Indiana courts, so no row has "US".
CONTRACT_CODES = {"IN": "US-IN"}


def upgrade() -> None:
    rename_jurisdictions(CONTRACT_CODES)


def downgrade() -> None:
    rename_jurisdictions({new: old for old, new in CONTRACT_CODES.items()})


# Rewrites law.case_law_chunks.jurisdiction in place.
# This has to be a migration, not just a change to records.COURTS: jurisdiction is part of the
# upsert key (uq_case_law_chunks_source_chunk), so re-ingesting under the new code without
# renaming first would add every opinion a second time instead of updating it.
# Unlike 0005, the vector index is left in place: the table is small enough that updating it
# row by row is quick.
# Input: renames (old code -> new code)
# Output: none
# Used in: upgrade, downgrade
def rename_jurisdictions(renames: dict[str, str]) -> None:
    update = sa.text("UPDATE law.case_law_chunks SET jurisdiction = :new WHERE jurisdiction = :old")
    for old, new in renames.items():
        op.execute(update.bindparams(old=old, new=new))
