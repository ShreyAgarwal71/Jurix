"""Content-free resource fences prevent late workers from restoring deleted history."""

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import APP_SCHEMA, Base


class HistoryDeletion(Base):
    __tablename__ = "history_deletions"
    __table_args__ = {"schema": APP_SCHEMA}

    resource_kind: Mapped[str] = mapped_column(String(16), primary_key=True)
    resource_id: Mapped[str] = mapped_column(String(64), primary_key=True)
