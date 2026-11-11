from datetime import datetime
from uuid import uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import APP_SCHEMA, Base


class ClauseQuestion(Base):
    """A question a user asked about one clause of their document, and its checked answer
    (US-07-E, T-127). app/services/clause_questions.py stores one row per question asked, a
    repeat included.

    The check constraints repeat the story's rules, so the table can never hold a question of
    the wrong length or an answer over 150 words. Deleting the document or the clause deletes
    its questions (Shrey's document delete and Khue's account deletion rely on it).
    """

    __tablename__ = "clause_questions"
    __table_args__ = (
        CheckConstraint(
            "length(question) BETWEEN 5 AND 500", name="clause_question_question_length"
        ),
        CheckConstraint(
            "jurisdiction IN ('US-IN', 'US-FED')", name="clause_question_valid_jurisdiction"
        ),
        CheckConstraint("status IN ('answered', 'no_answer')", name="clause_question_valid_status"),
        # The story's 150 words (CLAUSE_MAX_WORDS); an answered question has words, a
        # no_answer one has none.
        CheckConstraint(
            "word_count BETWEEN 0 AND 150 AND (word_count > 0) = (status = 'answered')",
            name="clause_question_word_count",
        ),
        {"schema": APP_SCHEMA},
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: str(uuid4()))
    # The Clerk user id, as documents.user_id stores it: the question belongs to this user.
    user_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    document_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(f"{APP_SCHEMA}.documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # Indexed: when a clause is deleted, the database looks its questions up by this column.
    clause_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(f"{APP_SCHEMA}.clauses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    question: Mapped[str] = mapped_column(Text, nullable=False)
    jurisdiction: Mapped[str] = mapped_column(String(16), nullable=False)
    # "answered" when a sentence passed every check, else "no_answer".
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    # AnswerSentence objects (app/schemas/generation.py); empty for no_answer.
    sentences: Mapped[list[dict]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    word_count: Mapped[int] = mapped_column(Integer, nullable=False)
    # The ValidationReport, stored whenever the model was asked; null only when no source
    # passed the relevance gate, so the model was never asked.
    validation_report: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    # The search's hits (RetrievalHit objects), kept as the evidence the answer came from.
    available_sources: Mapped[list[dict]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
