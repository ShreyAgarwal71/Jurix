from datetime import datetime
from uuid import uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import APP_SCHEMA, Base


class ClauseClassification(Base):
    """A completion record, including clauses with no listed risk."""

    __tablename__ = "clause_classifications"
    __table_args__ = {"schema": APP_SCHEMA}

    clause_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(f"{APP_SCHEMA}.clauses.id", ondelete="CASCADE"),
        primary_key=True,
    )
    classification_version: Mapped[str] = mapped_column(String(40), nullable=False)
    job_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class ClauseRisk(Base):
    """One accepted risk label for a completed classification."""

    __tablename__ = "clause_risks"
    __table_args__ = (
        CheckConstraint(
            "category IN ('mandatory_arbitration', 'auto_renewal', "
            "'unilateral_amendment', 'liability_waiver', 'non_compete')",
            name="clause_risk_valid_category",
        ),
        CheckConstraint(
            "word_count BETWEEN 1 AND 25",
            name="clause_risk_word_limit",
        ),
        CheckConstraint(
            "length(trim(reason)) > 0 AND length(trim(quote)) > 0",
            name="clause_risk_nonempty_text",
        ),
        {"schema": APP_SCHEMA},
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: str(uuid4()),
    )
    clause_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(
            f"{APP_SCHEMA}.clause_classifications.clause_id",
            ondelete="CASCADE",
        ),
        nullable=False,
        unique=True,
    )
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    quote: Mapped[str] = mapped_column(Text, nullable=False)
    word_count: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
