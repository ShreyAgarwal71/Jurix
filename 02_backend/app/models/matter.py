from datetime import datetime
from uuid import uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import APP_SCHEMA, Base


class Matter(Base):
    __tablename__ = "matters"
    __table_args__ = (
        CheckConstraint(
            "length(trim(name)) BETWEEN 1 AND 200",
            name="matter_name_length",
        ),
        CheckConstraint(
            "status IN ('open', 'archived')",
            name="matter_valid_status",
        ),
        CheckConstraint(
            "jurisdiction IN ('US-IN', 'US-FED')",
            name="matter_valid_jurisdiction",
        ),
        {"schema": APP_SCHEMA},
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: str(uuid4()),
    )

    user_id: Mapped[int] = mapped_column(
        ForeignKey(f"{APP_SCHEMA}.users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    name: Mapped[str] = mapped_column(String(200), nullable=False)

    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    jurisdiction: Mapped[str | None] = mapped_column(String(16), nullable=True)

    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="open",
        server_default="open",
    )

    tags: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default="[]",
    )

    research_query_id: Mapped[str | None] = mapped_column(
        String(64),
        ForeignKey(
            f"{APP_SCHEMA}.research_queries.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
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
        onupdate=func.now(),
    )
