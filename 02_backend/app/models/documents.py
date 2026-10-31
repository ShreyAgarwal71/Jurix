from datetime import datetime
from uuid import uuid4

from sqlalchemy import CheckConstraint, DateTime, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import APP_SCHEMA, Base


class Document(Base):
    """A user's uploaded or pasted document."""

    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('upload', 'paste')",
            name="document_valid_kind",
        ),
        CheckConstraint(
            "format IN ('pdf', 'docx', 'txt', 'text')",
            name="document_valid_format",
        ),
        CheckConstraint(
            "status = 'ready'",
            name="document_valid_status",
        ),
        CheckConstraint(
            "length(trim(title)) BETWEEN 1 AND 120",
            name="document_title_length",
        ),
        CheckConstraint(
            "character_count > 0 AND character_count = length(text)",
            name="document_character_count",
        ),
        CheckConstraint(
            """
            (
                kind = 'upload'
                AND format IN ('pdf', 'docx', 'txt')
                AND file_name IS NOT NULL
                AND size_bytes IS NOT NULL
                AND size_bytes BETWEEN 1 AND 20000000
            )
            OR
            (
                kind = 'paste'
                AND format = 'text'
                AND file_name IS NULL
                AND size_bytes IS NULL
                AND character_count <= 100000
            )
            """,
            name="document_valid_input_metadata",
        ),
        {"schema": APP_SCHEMA},
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: str(uuid4()),
    )

    user_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)

    title: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
    )

    kind: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
    )

    format: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
    )

    file_name: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    size_bytes: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    character_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    text: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    extraction_layout: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        server_default="ready",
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
