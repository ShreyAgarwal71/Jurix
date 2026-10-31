from uuid import uuid4

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import APP_SCHEMA, Base


class Clause(Base):
    """A stable, stored section of a user's document."""

    __tablename__ = "clauses"

    __table_args__ = (
        UniqueConstraint(
            "document_id",
            "position",
            name="clause_unique_document_position",
        ),
        CheckConstraint(
            "position >= 1",
            name="clause_positive_position",
        ),
        CheckConstraint(
            "start_char >= 0 AND end_char > start_char",
            name="clause_valid_range",
        ),
        CheckConstraint(
            "length(text) = end_char - start_char",
            name="clause_text_matches_range_length",
        ),
        {"schema": APP_SCHEMA},
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: str(uuid4()),
    )

    document_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(f"{APP_SCHEMA}.documents.id", ondelete="CASCADE"),
        nullable=False,
    )

    position: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    heading: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    text: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    start_char: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    end_char: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    structure: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
