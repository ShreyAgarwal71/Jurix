from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import LAW_SCHEMA, Base

# Values of law.corpus_runs.corpus_type and .status that the services read. The ingestion
# commands write the same strings (CORPUS_TYPE and SUCCEEDED in app/ingestion); they are named
# here because the services must not import the ingestion modules.
STATUTE_CORPUS, CASE_LAW_CORPUS = "statute", "case_law"
SUCCEEDED = "succeeded"


class CorpusRun(Base):
    """One ingestion run for one upstream source; the basis for the "last refreshed" date."""

    __tablename__ = "corpus_runs"
    __table_args__ = {"schema": LAW_SCHEMA}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    corpus_type: Mapped[str] = mapped_column(String(32))  # "case_law" | "statute"
    source_name: Mapped[str] = mapped_column(String(128))
    status: Mapped[str] = mapped_column(String(16))  # "running" | "succeeded" | "failed"
    records_added: Mapped[int] = mapped_column(Integer, default=0)
    # documents the run skipped as malformed, without text, etc. (migration 0012; 0 by default)
    records_skipped: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # What a refresh changed (migration 0021): sections stored that were not before, and sections
    # removed because the source no longer has them. For case law a "section" is an opinion.
    # NULL for runs that did not count them, such as the ingestion commands' own runs.
    sections_added: Mapped[int | None] = mapped_column(Integer)
    sections_removed: Mapped[int | None] = mapped_column(Integer)
    # Why a failed run failed (app/ingestion/runs.py describe_error); NULL unless it failed.
    error: Mapped[str | None] = mapped_column(Text)
    # What the run's text is current through, shown as "Current through <label>" (migration
    # 0022; app/ingestion/runs.py builds it), e.g. "release point 119-138 (November 3, 2026)".
    # NULL when unknown.
    current_through: Mapped[str | None] = mapped_column(Text)
