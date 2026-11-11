"""The job envelope of GET /operations/{job_id} (T-100; 03_documents/05 API Contract.md,
section 17): a model job's state, its progress and, once it ends, its result or its safe error.
app/services/jobs.py builds it from a row of app.operations.
"""

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_serializer


class JobProgress(BaseModel):
    """How far a job is: `completed` of `total` clauses or cases."""

    model_config = ConfigDict(extra="forbid")

    completed: int
    total: int
    unit: Literal["clauses", "cases"]


class JobError(BaseModel):
    """A failed job's error: the same safe object as the `error` of the common error envelope."""

    model_config = ConfigDict(extra="forbid")

    code: str
    message: str
    retryable: bool
    details: list = Field(default_factory=list)


class JobResponse(BaseModel):
    """The contract's job envelope, its eleven fields in the contract's order."""

    model_config = ConfigDict(extra="forbid")

    job_id: str
    operation: Literal[
        "extract_facts",
        "generate_answer",
        "explain_document",
        "classify_document",
        "evaluation",
    ]
    resource_id: str  # the query, retrieval, document or evaluation run, by operation
    status: Literal["queued", "running", "completed", "failed"]
    # The estimated seconds until the next model call may start; 0 once the job has ended.
    wait_seconds: int
    progress: JobProgress | None  # null where no count fits
    result: dict | None  # set only on a completed job
    error: JobError | None  # set only on a failed job
    created_at: datetime
    updated_at: datetime
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."

    @field_serializer("created_at", "updated_at", when_used="json")
    def serialize_timestamp(self, value: datetime) -> str:
        return value.astimezone(UTC).isoformat().replace("+00:00", "Z")
