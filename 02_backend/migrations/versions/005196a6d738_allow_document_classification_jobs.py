"""Allow document classification jobs

Revision ID: 005196a6d738
Revises: 3392a005e0ae
Create Date: 2026-11-11 11:25:20.676665

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '005196a6d738'
down_revision: Union[str, Sequence[str], None] = '3392a005e0ae'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint(
        "operation_valid_operation",
        "operations",
        schema="app",
        type_="check",
    )
    op.create_check_constraint(
        "operation_valid_operation",
        "operations",
        "operation IN ('extract_facts', 'generate_answer', "
        "'explain_document', 'classify_document', 'evaluation')",
        schema="app",
    )


def downgrade() -> None:
    op.drop_constraint(
        "operation_valid_operation",
        "operations",
        schema="app",
        type_="check",
    )
    op.create_check_constraint(
        "operation_valid_operation",
        "operations",
        "operation IN ('extract_facts', 'generate_answer', "
        "'explain_document', 'evaluation')",
        schema="app",
    )
