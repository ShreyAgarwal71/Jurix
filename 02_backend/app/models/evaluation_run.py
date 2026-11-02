from datetime import datetime
from uuid import uuid4

from sqlalchemy import Boolean, CheckConstraint, DateTime, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import APP_SCHEMA, Base


class EvaluationRun(Base):
    """One run of the evaluation command (US-07-H, T-90; 03_documents/05 API Contract.md,
    section 18): the commit it ran on, its scores, the evidence of every case and its Markdown
    report. `python -m app.eval` (app/eval/run.py) writes it; GET /admin/evaluation and
    GET /admin/evaluation/{run_id} (app/routers/evaluation.py) read it.
    """

    __tablename__ = "evaluation_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('running', 'completed', 'failed')", name="evaluation_run_status"
        ),
        {"schema": APP_SCHEMA},
    )

    id: Mapped[str] = mapped_column(
        String(64), primary_key=True, default=lambda: f"eval_{uuid4().hex}"
    )
    # running while the command works, then completed or failed. A run whose process was killed
    # stays running: nothing marks it failed (README, "Evaluation").
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    # Indexed for the list of runs, newest first.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), index=True
    )
    # When the run ended, completed or failed; null while it runs.
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # The full hash of the commit the command ran on; null when git could not tell.
    git_commit: Mapped[str | None] = mapped_column(String(40), nullable=True)
    # Whether the working tree had uncommitted changes then (an untracked file counts).
    working_tree_dirty: Mapped[bool] = mapped_column(Boolean, nullable=False)
    # The suite_version of app/eval/cases.json: runs of different suites are never compared.
    suite_version: Mapped[str] = mapped_column(String(32), nullable=False)
    # A completed run's scores: {"retrieval", "answers", "contracts"}. none_as_null: None is
    # stored as SQL NULL, not as the JSON value null (as in app/models/operation.py).
    summary: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True), nullable=True)
    # A completed run's evidence: {"retrieval_cases", "answer_cases", "contract_cases"}.
    detail: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True), nullable=True)
    # A failed run's safe error: {"code", "message", "retryable", "details"}.
    error: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True), nullable=True)
    # The report the command wrote to its file, so that the admin page can show it.
    report_markdown: Mapped[str | None] = mapped_column(Text, nullable=True)
