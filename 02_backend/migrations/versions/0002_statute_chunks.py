"""statute_chunks: one row per embedded statute chunk

Revision ID: 0002
Revises: 0001
Create Date: 2026-10-02

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector


# revision identifiers, used by Alembic.
revision: str = "0002"
down_revision: Union[str, Sequence[str], None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # The case-law chunk table takes its ids from this sequence too, so that an id names one
    # source across both tables. It is therefore not OWNED BY this table.
    op.execute("CREATE SEQUENCE law.source_id_seq AS BIGINT")

    op.create_table(
        "statute_chunks",
        # Shared with the case-law chunk table.
        sa.Column(
            "id",
            sa.BigInteger(),
            server_default=sa.text("nextval('law.source_id_seq')"),
            primary_key=True,
        ),
        sa.Column("jurisdiction", sa.Text(), nullable=False),
        sa.Column("source_type", sa.Text(), server_default="statute", nullable=False),
        sa.Column("external_id", sa.Text(), nullable=False),
        sa.Column("citation", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("lead_in", sa.Text(), nullable=True),
        # A migration is a fixed snapshot, so the dimension is written out here; the model reads
        # the shared constant app.ai.embeddings.EMBEDDING_DIM.
        sa.Column("embedding", Vector(384), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("corpus_run_id", sa.Integer(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        # Statute-only.
        sa.Column("code_title", sa.Text(), nullable=False),
        sa.Column("title_name", sa.Text(), nullable=False),
        sa.Column("section", sa.Text(), nullable=False),
        sa.Column("history", sa.Text(), server_default="", nullable=False),
        sa.Column("effective_date", sa.Date(), nullable=True),
        sa.ForeignKeyConstraint(["corpus_run_id"], ["law.corpus_runs.id"]),
        sa.UniqueConstraint(
            "jurisdiction",
            "external_id",
            "chunk_index",
            name="uq_statute_chunks_source_chunk",
        ),
        schema="law",
    )
    op.create_index(
        "ix_statute_chunks_embedding",
        "statute_chunks",
        ["embedding"],
        schema="law",
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )


def downgrade() -> None:
    op.drop_index("ix_statute_chunks_embedding", table_name="statute_chunks", schema="law")
    op.drop_table("statute_chunks", schema="law")
    op.execute("DROP SEQUENCE law.source_id_seq")
