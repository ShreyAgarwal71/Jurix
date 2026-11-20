from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.operations import JobError
from app.schemas.retrieval import RetrievalHit


class ClauseLawResponse(BaseModel):
    """Saved legal evidence for a flagged clause in one jurisdiction."""

    model_config = ConfigDict(extra="forbid")

    retrieval_id: str | None
    jurisdiction: Literal["US-IN", "US-FED"]
    status: Literal[
        "pending",
        "running",
        "results_found",
        "no_relevant_results",
        "failed",
    ]
    sources: list[RetrievalHit] = Field(default_factory=list, max_length=3)
    error: JobError | None = None
