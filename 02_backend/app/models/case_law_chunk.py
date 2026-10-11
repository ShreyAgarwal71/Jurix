# The law.case_law_chunks table: one row per embedded chunk of a court opinion.
#
# The columns from `id` to `updated_at` match law.statute_chunks name for name, so retrieval and
# GET /sources/{id} can read both tables the same way (`source_type` tells them apart). Ids come
# from law.source_id_seq, which both tables share, so an id points to exactly one source.
# A chunk is identified by (jurisdiction, external_id, chunk_index); ingest.py upserts on that,
# so re-running the ingestion updates rows instead of duplicating them.

from datetime import date, datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.ai.embeddings import EMBEDDING_DIM
from app.core.db import LAW_SCHEMA, Base

SOURCE_TYPE = "case_law"
SOURCE_CHUNK_CONSTRAINT = "uq_case_law_chunks_source_chunk"
# defined out here because inside the class the column named `text` hides sqlalchemy's text()
NEXT_SOURCE_ID = text(f"nextval('{LAW_SCHEMA}.source_id_seq')")


# One embedded chunk of an opinion. Each row repeats its opinion's details (citation, court,
# date...) so a search hit has everything needed to cite it without a join.
# Input: built from a records.CaseLawChunk in ingest.py
# Output: a row in law.case_law_chunks
# Used in: ingest.py (writes), retrieval and GET /sources/{id} (reads, week 2)
class CaseLawChunk(Base):
    __tablename__ = "case_law_chunks"
    __table_args__ = (
        UniqueConstraint(
            "jurisdiction", "external_id", "chunk_index", name=SOURCE_CHUNK_CONSTRAINT
        ),
        # for vector search; only used when a query orders by cosine distance (<=>)
        Index(
            "ix_case_law_chunks_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
        {"schema": LAW_SCHEMA},
    )

    # ---- shared with law.statute_chunks ----
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, server_default=NEXT_SOURCE_ID)
    jurisdiction: Mapped[str] = mapped_column(Text)  # "US-IN" or "US-FED"
    source_type: Mapped[str] = mapped_column(Text, server_default=SOURCE_TYPE)
    external_id: Mapped[str] = mapped_column(Text)  # CourtListener's opinion id
    citation: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)  # the case name
    chunk_index: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    # statutes use this for the words leading into a subsection; opinions don't have it
    lead_in: Mapped[str | None] = mapped_column(Text)
    # embedding of chunker.embedding_text(chunk): the heading line, then the text
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIM))
    source_url: Mapped[str] = mapped_column(Text)
    # the ingestion run that last wrote this row
    corpus_run_id: Mapped[int] = mapped_column(Integer, ForeignKey(f"{LAW_SCHEMA}.corpus_runs.id"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    # ---- case law only ----
    court: Mapped[str] = mapped_column(Text)  # CourtListener's court id, e.g. "indctapp"
    court_name: Mapped[str] = mapped_column(Text)  # "Indiana Court of Appeals"
    docket_number: Mapped[str] = mapped_column(Text, server_default="")
    decision_date: Mapped[date] = mapped_column(Date)


# Full-text index for keyword search (week 2). A query only uses it if it searches the exact
# same expression: to_tsvector('english', text).
Index(
    "ix_case_law_chunks_text_search",
    func.to_tsvector(text("'english'"), CaseLawChunk.text),
    postgresql_using="gin",
)
