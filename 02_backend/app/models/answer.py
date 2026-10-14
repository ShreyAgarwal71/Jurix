from datetime import datetime
from uuid import uuid4

from sqlalchemy import DateTime, Integer, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import APP_SCHEMA, Base


class Answer(Base):
    """A generated answer, stored as POST /research/generate returned it.

    One row per user, retrieval and facts revision: a repeat request for the same retrieval
    returns the stored row instead of calling the model again (Noah, 2026-10-12). No foreign
    keys yet: the retrieval snapshot table does not exist (Rachel, T-24 to T-27), and the demo
    fixture's query id names no row of app.research_queries.
    """

    __tablename__ = "answers"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "retrieval_id", "facts_revision", name="one_answer_per_retrieval_revision"
        ),
        {"schema": APP_SCHEMA},
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: str(uuid4()))
    # The Clerk user id, as research_queries stores it: the answer belongs to this user.
    user_id: Mapped[str] = mapped_column(String(255), nullable=False)
    query_id: Mapped[str] = mapped_column(String(64), nullable=False)
    retrieval_id: Mapped[str] = mapped_column(String(64), nullable=False)
    facts_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    # "answered", or "insufficient_support" when no sentence survived finish_answer.
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    sentences: Mapped[list[dict]] = mapped_column(JSONB, nullable=False)  # AnswerSentence objects
    word_count: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
