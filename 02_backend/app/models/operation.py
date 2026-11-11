from datetime import datetime
from uuid import uuid4

from sqlalchemy import CheckConstraint, DateTime, Index, Integer, String, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import APP_SCHEMA, Base


class Operation(Base):
    """One model job (T-100; 03_documents/05 API Contract.md, section 17): what it does, for
    whom, how far it is, and once it ends its result or its safe error. GET /operations/{job_id}
    returns it as the job envelope; app/services/jobs.py writes it.
    """

    __tablename__ = "operations"
    __table_args__ = (
        CheckConstraint(
            "operation IN ('extract_facts', 'generate_answer', "
            "'explain_document', 'classify_document', 'evaluation')",
            name="operation_valid_operation",
        ),
        CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'failed')",
            name="operation_valid_status",
        ),
        CheckConstraint(
            "unit IS NULL OR unit IN ('clauses', 'cases')",
            name="operation_valid_unit",
        ),
        # Progress is all three columns or none of them, and never more done than there is.
        CheckConstraint(
            "(completed IS NULL AND total IS NULL AND unit IS NULL) OR "
            "(completed IS NOT NULL AND total IS NOT NULL AND unit IS NOT NULL "
            "AND completed BETWEEN 0 AND total)",
            name="operation_valid_progress",
        ),
        # The contract's "at most one active job" for a user, operation and resource, kept by
        # the database itself: of two starts at the same moment, the second insert is refused
        # (start_job in app/services/jobs.py).
        Index(
            "one_active_job",
            "user_id",
            "operation",
            "resource_id",
            unique=True,
            postgresql_where=text("status IN ('queued', 'running')"),
        ),
        {"schema": APP_SCHEMA},
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: str(uuid4()))
    # The Clerk user id, as app.answers stores it: the job belongs to this user.
    user_id: Mapped[str] = mapped_column(String(255), nullable=False)
    # extract_facts, generate_answer, explain_document or evaluation.
    operation: Mapped[str] = mapped_column(String(32), nullable=False)
    # The query, retrieval, document or evaluation run the job works on, by its operation.
    resource_id: Mapped[str] = mapped_column(String(64), nullable=False)
    # queued, running, completed or failed.
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    # "3 of 12 clauses": completed of total, in unit (clauses or cases); null when no count fits.
    completed: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total: Mapped[int | None] = mapped_column(Integer, nullable=True)
    unit: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # A completed job's result, such as {"kind": "document", "document_id": "..."}.
    # none_as_null: None is stored as SQL NULL, not as the JSON value null.
    # Saved request options used by the worker, such as jurisdiction.
    input_data: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    result: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True), nullable=True)
    # A failed job's safe error: {"code", "message", "retryable", "details"}; None as SQL NULL.
    error: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    # clock_timestamp(), not now(), on a change: now() is the time the transaction began, so
    # every change inside one transaction (a test's, which is one rolled-back transaction) would
    # keep the same time.
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.clock_timestamp(),
    )
