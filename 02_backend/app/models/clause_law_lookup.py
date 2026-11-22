from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import APP_SCHEMA, Base
from app.models.retrieval import new_retrieval_id


class ClauseLawLookup(Base):
    """Saved search state and evidence for one flagged clause and scope."""

    __tablename__ = "clause_law_lookups"
    __table_args__ = (
        UniqueConstraint(
            "clause_id",
            "jurisdiction",
            name="clause_law_unique_scope",
        ),
        CheckConstraint(
            "jurisdiction IN ('US-IN', 'US-FED')",
            name="clause_law_valid_scope",
        ),
        CheckConstraint(
            "status IN ('pending', 'running', 'results_found', 'no_relevant_results', 'failed')",
            name="clause_law_valid_status",
        ),
        {"schema": APP_SCHEMA},
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=new_retrieval_id,
    )
    clause_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(
            f"{APP_SCHEMA}.clause_risks.clause_id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    jurisdiction: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="pending",
    )
    search_text: Mapped[str] = mapped_column(Text, nullable=False)
    hits: Mapped[list[dict]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
    )
    error: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
