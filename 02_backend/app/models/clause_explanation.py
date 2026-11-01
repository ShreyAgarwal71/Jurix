from datetime import datetime
from uuid import uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import APP_SCHEMA, Base


class ClauseExplanation(Base):
    """A clause's accepted plain-language explanation (US-03-E, T-72; 03_documents/05 API
    Contract.md, section 11). app/services/explanations.py stores one row per clause, and only
    an explanation that passed its checks: the two check constraints below repeat them, so the
    table can never hold a long or flagged one. GET /documents/{document_id} shows it on its
    clause.
    """

    __tablename__ = "clause_explanations"
    __table_args__ = (
        UniqueConstraint("clause_id", name="clause_explanation_one_per_clause"),
        # The story's 60 words (MAX_WORDS in app/services/clause_explanation.py).
        CheckConstraint("word_count BETWEEN 1 AND 60", name="clause_explanation_word_limit"),
        # The advice rules of app/services/advice_check.py found nothing; a flagged explanation
        # is never stored.
        CheckConstraint("advice_check = 'not_flagged'", name="clause_explanation_advice_check"),
        {"schema": APP_SCHEMA},
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: str(uuid4()))
    clause_id: Mapped[str] = mapped_column(
        String(64), ForeignKey(f"{APP_SCHEMA}.clauses.id", ondelete="CASCADE"), nullable=False
    )
    # The clause's document, so that a document's explanations are read without a join.
    document_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(f"{APP_SCHEMA}.documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)
    word_count: Mapped[int] = mapped_column(Integer, nullable=False)
    advice_check: Mapped[str] = mapped_column(String(16), nullable=False)
    # The job (a row of app.operations) that wrote it.
    job_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
