"""case_law_chunks: one row per embedded chunk of a court opinion

Revision ID: case_law_chunks
Revises: intake_team_merge
Create Date: 2026-10-03

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector


# revision identifiers, used by Alembic.
revision: str = "case_law_chunks"
down_revision: Union[str, Sequence[str], None] = "intake_team_merge"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "case_law_chunks",
        # shared with statute_chunks; ids come from the sequence migration 0002 created
        sa.Column(
            "id",
            sa.BigInteger(),
            server_default=sa.text("nextval('law.source_id_seq')"),
            primary_key=True,
        ),
        sa.Column("jurisdiction", sa.Text(), nullable=False),
        sa.Column("source_type", sa.Text(), server_default="case_law", nullable=False),
        sa.Column("external_id", sa.Text(), nullable=False),
        sa.Column("citation", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("lead_in", sa.Text(), nullable=True),
        # written out as a number since a migration is a fixed snapshot (EMBEDDING_DIM = 384)
        sa.Column("embedding", Vector(384), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("corpus_run_id", sa.Integer(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        # case law only
        sa.Column("court", sa.Text(), nullable=False),
        sa.Column("court_name", sa.Text(), nullable=False),
        sa.Column("docket_number", sa.Text(), server_default="", nullable=False),
        sa.Column("decision_date", sa.Date(), nullable=False),
        sa.ForeignKeyConstraint(["corpus_run_id"], ["law.corpus_runs.id"]),
        sa.UniqueConstraint(
            "jurisdiction",
            "external_id",
            "chunk_index",
            name="uq_case_law_chunks_source_chunk",
        ),
        schema="law",
    )
    op.create_index(
        "ix_case_law_chunks_embedding",
        "case_law_chunks",
        ["embedding"],
        schema="law",
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )
    # keyword search (week 2) has to use this exact expression to hit the index
    op.create_index(
        "ix_case_law_chunks_text_search",
        "case_law_chunks",
        [sa.text("to_tsvector('english', text)")],
        schema="law",
        postgresql_using="gin",
    )


def downgrade() -> None:
    op.drop_index("ix_case_law_chunks_text_search", table_name="case_law_chunks", schema="law")
    op.drop_index("ix_case_law_chunks_embedding", table_name="case_law_chunks", schema="law")
    op.drop_table("case_law_chunks", schema="law")
    # law.source_id_seq is left alone: statute_chunks still uses it
