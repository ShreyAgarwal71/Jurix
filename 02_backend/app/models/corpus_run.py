from datetime import datetime

from sqlalchemy import DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import LAW_SCHEMA, Base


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
