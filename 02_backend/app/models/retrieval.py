# The app.retrievals table: one row per POST /research/retrieve (US-04-D, T-24).
#
# The API contract (section 4) calls this the retrieval snapshot: "including passage text and
# scope, keyed by retrieval_id. It is the input to generation and preserves evidence even if
# ingestion later updates a passage." So the hits are stored whole, excerpts included, exactly
# as the response returned them, and never re-read from the chunk tables.
# Noah's app/services/answers.py reads it for every retrieval except the demo fixture's id
# ret_demo_01, which it still answers from the fixture until Sprint 2.

from datetime import datetime
from uuid import uuid4

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import APP_SCHEMA, Base


# A new retrieval id, "ret_" and 32 hex digits. Ids are opaque to clients (contract).
def new_retrieval_id() -> str:
    return f"ret_{uuid4().hex}"


# One stored retrieval: its scope, its status, and its hits.
# Used in: services/retrieval.py (writes), app/services/answers.py (reads)
class Retrieval(Base):
    __tablename__ = "retrievals"
    __table_args__ = {"schema": APP_SCHEMA}

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_retrieval_id)
    query_id: Mapped[str] = mapped_column(
        String(64), ForeignKey(f"{APP_SCHEMA}.research_queries.id"), nullable=False, index=True
    )
    # The Clerk user id, as research_queries and answers store it: the retrieval belongs to them.
    user_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    # The research request's facts_revision at retrieval time (Shrey's research_queries);
    # generation refuses the snapshot once the request's facts are confirmed again (409).
    facts_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    # "results_found" or "no_relevant_results"
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    jurisdiction: Mapped[str] = mapped_column(String(16), nullable=False)
    issue_category: Mapped[str] = mapped_column(String(32), nullable=False)
    # The text that was searched: the description plus the confirmed facts.
    search_text: Mapped[str] = mapped_column(String, nullable=False)
    # RetrievalHit objects, in rank order
    hits: Mapped[list[dict]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
