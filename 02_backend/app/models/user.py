from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, String, false
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import APP_SCHEMA, Base


class User(Base):
    """User database model."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "default_jurisdiction IN ('US-IN', 'US-FED')", name="valid_default_jurisdiction"
        ),
        CheckConstraint("theme IN ('light', 'dark', 'system')", name="valid_theme"),
        CheckConstraint("answer_style IN ('detailed', 'simple')", name="valid_answer_style"),
        CheckConstraint("length(trim(display_name)) > 0", name="display_name_not_blank"),
        {"schema": APP_SCHEMA},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    clerk_user_id: Mapped[str] = mapped_column(unique=True, index=True, nullable=False)
    email: Mapped[str] = mapped_column(unique=True, index=True, nullable=False)
    role: Mapped[str] = mapped_column(String(20), default="user", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(80))
    default_jurisdiction: Mapped[str | None] = mapped_column(String(16))
    theme: Mapped[str] = mapped_column(
        String(16), default="system", server_default="system", nullable=False
    )
    walkthrough_seen: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )

    history_paused: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )
    # The style new answers are written in (T-141): "detailed", the style every answer had
    # before the setting existed, or "simple" (STYLE_LIMITS in app/services/generation.py).
    answer_style: Mapped[str] = mapped_column(
        String(16), default="detailed", server_default="detailed", nullable=False
    )
