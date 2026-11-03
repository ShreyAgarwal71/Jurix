from uuid import uuid4

from sqlalchemy import CheckConstraint, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import APP_SCHEMA, Base


class LegalAidOrganization(Base):
    """A publicly verified legal-aid directory entry."""

    __tablename__ = "legal_aid_orgs"

    __table_args__ = (
        CheckConstraint(
            "jurisdiction IN ('US-IN', 'US-FED')",
            name="legal_aid_supported_jurisdiction",
        ),
        {"schema": APP_SCHEMA},
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: str(uuid4()),
    )

    name: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    jurisdiction: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
    )

    phone: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
    )

    website: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
