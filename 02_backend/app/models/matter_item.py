from datetime import datetime
from uuid import uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import APP_SCHEMA, Base


class MatterItem(Base):
    __tablename__ = "matter_items"
    __table_args__ = (
        CheckConstraint(
            "item_type IN ('answer', 'case', 'statute', 'document')",
            name="matter_item_valid_type",
        ),
        UniqueConstraint(
            "matter_id",
            "item_type",
            "item_id",
            name="uq_matter_item",
        ),
        {"schema": APP_SCHEMA},
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: str(uuid4()),
    )

    matter_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(f"{APP_SCHEMA}.matters.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    item_type: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
    )

    item_id: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
