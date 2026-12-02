"""The explanation fields of a document's detail (US-03-E, T-72; 03_documents/05 API
Contract.md, section 11): each clause's stored explanation, and how far the document's
explanations are. app/services/explanations.py builds both.
"""

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_serializer

from app.schemas.feedback import FeedbackResponse


class ExplanationResponse(BaseModel):
    """A clause's accepted explanation, read from its row of app.clause_explanations."""

    model_config = ConfigDict(extra="forbid", from_attributes=True, populate_by_name=True)

    explanation_id: str | None = Field(default=None, validation_alias="id")
    my_feedback: FeedbackResponse | None = None
    text: str
    word_count: int
    advice_check: Literal["not_flagged"]  # a flagged explanation is never stored
    created_at: datetime

    @field_serializer("created_at", when_used="json")
    def serialize_timestamp(self, value: datetime) -> str:
        return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


class ExplanationProgress(BaseModel):
    """`explained` of the document's `total` clauses have a stored explanation; `status` and
    `job_id` are those of the newest explanation job, or not_started and null before any.
    """

    model_config = ConfigDict(extra="forbid")

    status: Literal["not_started", "queued", "running", "completed", "failed"]
    explained: int
    total: int
    job_id: str | None
