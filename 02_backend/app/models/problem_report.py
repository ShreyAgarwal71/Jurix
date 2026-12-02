from datetime import datetime
from uuid import uuid4

from sqlalchemy import BigInteger, CheckConstraint, DateTime, Identity, Index, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import APP_SCHEMA, Base


class ProblemReport(Base):
    __tablename__ = "problem_reports"
    __table_args__ = (
        CheckConstraint("status IN ('open', 'resolved')", name="problem_report_status"),
        CheckConstraint(
            "length(trim(description)) BETWEEN 10 AND 2000", name="problem_report_description"
        ),
        CheckConstraint(
            "(status = 'open' AND resolved_at IS NULL) OR (status = 'resolved' AND resolved_at IS NOT NULL)",
            name="problem_report_resolution",
        ),
        Index("problem_report_owner_order", "user_id", "received_at", "id"),
        {"schema": APP_SCHEMA},
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: str(uuid4()))
    reference_number: Mapped[int] = mapped_column(BigInteger, Identity(always=True), unique=True)
    user_id: Mapped[str] = mapped_column(String(255), nullable=False)
    page_address: Mapped[str] = mapped_column(String(2048), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    browser: Mapped[str] = mapped_column(String(500), nullable=False)
    last_failure: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(16), server_default="open", nullable=False)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp(), nullable=False
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
