from datetime import datetime
from uuid import uuid4

from sqlalchemy import CheckConstraint, DateTime, Integer, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import APP_SCHEMA, Base


class Answer(Base):
    """A generated answer, stored as POST /research/generate returned it.

    One row per user, retrieval and facts revision: a repeat request for the same retrieval
    returns the stored row instead of calling the model again (Noah, 2026-10-12). No foreign
    keys this sprint (Noah, 2026-10-27): the demo fixture's retrieval and query ids name no row
    of app.retrievals or app.research_queries.
    """

    __tablename__ = "answers"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "retrieval_id", "facts_revision", name="one_answer_per_retrieval_revision"
        ),
        CheckConstraint("answer_style IN ('detailed', 'simple')", name="valid_answer_style"),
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
    # The style the answer was written in (T-141): the user's setting when the answer was
    # generated, never changed after. Every answer stored before the setting is "detailed".
    answer_style: Mapped[str] = mapped_column(
        String(16), default="detailed", server_default="detailed", nullable=False
    )
    # Preserve the retrieval evidence for an insufficient-support answer.
    # Reopening must not regenerate it or read changed corpus content.
    available_sources: Mapped[list[dict]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default="[]",
    )
    # The ValidationReport of app/schemas/generation.py, as finish_answer made it (T-86); null
    # on a legacy answer.
    validation_report: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    # "two_check_v1" for an answer stored with its report; "legacy" for a row stored before
    # T-86, which only the support check passed (migration 0014 gave those rows this value).
    validation_version: Mapped[str] = mapped_column(
        String(32), nullable=False, server_default="legacy"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
