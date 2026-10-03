from sqlalchemy import DateTime
from sqlalchemy.orm import Mapped, mapped_column
from datetime import datetime

from app.core.db import APP_SCHEMA, Base


class User(Base):
    """User database model."""

    __tablename__ = "users"
    __table_args__ = {"schema": APP_SCHEMA}


    id: Mapped[int] = mapped_column(primary_key=True)
    clerk_user_id: Mapped[str] = mapped_column(
        unique=True,
        index=True,
        nullable=False
    )
    email: Mapped[str] = mapped_column(
        unique=True,
        index=True,
        nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)