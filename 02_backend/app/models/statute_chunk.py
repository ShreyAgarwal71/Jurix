"""The law.statute_chunks table: one row per embedded chunk of a statute section.

Two things a reader must know:
- Ids come from the sequence law.source_id_seq, which the case-law chunk table shares, so that an
  id names exactly one source across both tables and GET /sources/{id} is unambiguous. Migration
  0002 creates the sequence.
- A chunk is identified by (jurisdiction, external_id, chunk_index). The ingestion
  (app/ingestion/statutes/ingest.py) upserts on that constraint, so re-running it updates rows in
  place instead of adding duplicates.
"""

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

SOURCE_TYPE = "statute"
SOURCE_ID_SEQUENCE = f"{LAW_SCHEMA}.source_id_seq"
# Built outside the class: inside it, the column named `text` would hide sqlalchemy's text().
NEXT_SOURCE_ID = text(f"nextval('{SOURCE_ID_SEQUENCE}')")
# The upsert's conflict target.
SOURCE_CHUNK_CONSTRAINT = "uq_statute_chunks_source_chunk"


class StatuteChunk(Base):
    """One embedded chunk of a statute section, carrying its section's metadata.

    The team chose one table over a parent `statutes` table: each chunk repeats its section's
    citation, title, history and dates, so that a search hit holds everything needed to cite it,
    with no join. The columns from `id` to `updated_at` are shared, name for name, with the
    case-law chunk table, so that retrieval and GET /sources/{id} can read either table the same
    way; `source_type` tells the two apart. The columns after `updated_at` are statute-only.
    """

    __tablename__ = "statute_chunks"
    __table_args__ = (
        UniqueConstraint(
            "jurisdiction", "external_id", "chunk_index", name=SOURCE_CHUNK_CONSTRAINT
        ),
        # Serves nearest-neighbour search by cosine distance only: a query must order by the <=>
        # operator (Vector's cosine_distance) to use it.
        Index(
            "ix_statute_chunks_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
        {"schema": LAW_SCHEMA},
    )

    # --- Shared with the case-law chunk table -------------------------------------------------
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, server_default=NEXT_SOURCE_ID)
    jurisdiction: Mapped[str] = mapped_column(Text)  # "US-FED" | "US-IN"
    source_type: Mapped[str] = mapped_column(Text, server_default=SOURCE_TYPE)
    # The source's own identifier, verbatim: "/us/usc/t4/s113", "24-5-0.5-3-b".
    external_id: Mapped[str] = mapped_column(Text)
    citation: Mapped[str] = mapped_column(Text)  # "4 U.S.C. § 113", "Ind. Code § 24-5-0.5-3"
    title: Mapped[str] = mapped_column(Text)  # the section heading
    chunk_index: Mapped[int] = mapped_column(Integer)  # 0, 1, ... in reading order
    text: Mapped[str] = mapped_column(Text)
    # The words that introduce the chunk's first unit, such as the chapeau of its subsection.
    # NULL, never "", when there are none, so that "no lead-in" has one spelling in queries.
    lead_in: Mapped[str | None] = mapped_column(Text)
    # Of chunker.embedding_text: the citation and heading line, the lead-in, then the text.
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIM))
    source_url: Mapped[str] = mapped_column(Text)
    # The run that last wrote the row.
    corpus_run_id: Mapped[int] = mapped_column(Integer, ForeignKey(f"{LAW_SCHEMA}.corpus_runs.id"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    # --- Statute-only ---------------------------------------------------------------------------
    code_title: Mapped[str] = mapped_column(Text)  # "4", "7.1"
    title_name: Mapped[str] = mapped_column(Text)  # "FLAG AND SEAL, SEAT OF GOVERNMENT, ..."
    section: Mapped[str] = mapped_column(Text)  # "113", "24-5-0.5-3"
    # Enactment and amendment credits as published; "" when the source gives none.
    history: Mapped[str] = mapped_column(Text, server_default="")
    # NULL when the source states no date. NULL never means "in force today".
    effective_date: Mapped[date | None] = mapped_column(Date)


# Full-text index for keyword search. A query uses it only if it searches this exact expression,
# to_tsvector('english', text): the one law.case_law_chunks indexes too, so that one query form
# serves both tables. It is defined after the class because its expression refers to
# StatuteChunk.text, which exists only once the class has been built.
Index(
    "ix_statute_chunks_text_search",
    func.to_tsvector(text("'english'"), StatuteChunk.text),
    postgresql_using="gin",
)
