from datetime import datetime
from uuid import uuid4

from sqlalchemy import CheckConstraint, DateTime, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import APP_SCHEMA, Base


class Feedback(Base):
    __tablename__ = "feedback"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "target_type",
            "target_id",
            name="feedback_one_per_target",
        ),
        CheckConstraint(
            "target_type IN ('answer', 'explanation')",
            name="feedback_target_type",
        ),
        CheckConstraint(
            "rating IN ('up', 'down')",
            name="feedback_rating",
        ),
        CheckConstraint(
            "(rating = 'up' AND reason IS NULL AND comment IS NULL) OR "
            "(rating = 'down' AND reason IS NOT NULL AND reason IN "
            "('wrong_or_outdated_law', 'hard_to_understand', "
            "'missing_something_important', 'not_about_my_situation', 'other'))",
            name="feedback_reason",
        ),
        CheckConstraint(
            "comment IS NULL OR length(comment) <= 500",
            name="feedback_comment_length",
        ),
        {"schema": APP_SCHEMA},
    )

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: str(uuid4()),
    )
    user_id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        index=True,
    )
    target_type: Mapped[str] = mapped_column(String(16), nullable=False)
    target_id: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
    )
    rating: Mapped[str] = mapped_column(String(4), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(40))
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
