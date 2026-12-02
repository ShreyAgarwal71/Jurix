from datetime import datetime
from uuid import uuid4

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import APP_SCHEMA, Base


class ResearchQuery(Base):
    """Stored intake, including ownership and values controlled by the server."""

    __tablename__ = "research_queries"
    __table_args__ = (
        CheckConstraint("jurisdiction IN ('US-IN', 'US-FED')", name="valid_jurisdiction"),
        CheckConstraint(
            "issue_category IN ('housing', 'employment', 'contracts', 'other')",
            name="valid_issue_category",
        ),
        CheckConstraint("length(description) BETWEEN 20 AND 2000", name="description_length"),
        {"schema": APP_SCHEMA},
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: str(uuid4()),
    )
    user_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    jurisdiction: Mapped[str] = mapped_column(String(16), nullable=False)
    issue_category: Mapped[str] = mapped_column(String(32), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)

    facts_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        server_default="not_extracted",
    )
    confirmed_facts: Mapped[list[dict[str, str]] | None] = mapped_column(
        JSONB,
        nullable=True,
    )
    extracted_facts: Mapped[list[dict[str, str]] | None] = mapped_column(
        JSONB,
        nullable=True,
    )
    clarifying_questions: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default="[]",
    )
    facts_revision: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default="0",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.clock_timestamp(),
    )

    urgency_flags: Mapped[list[dict[str, str]]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default="[]",
    )
    urgency_dismissed: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )

    broadened_from_query_id: Mapped[str | None] = mapped_column(
        String(64),
        ForeignKey(f"{APP_SCHEMA}.research_queries.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    history_recorded: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true", nullable=False
    )
