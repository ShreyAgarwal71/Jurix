from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.operations import JobError


class DocumentStage(BaseModel):
    """The current processing stage, derived from jobs and saved clause work."""

    model_config = ConfigDict(extra="forbid")

    name: Literal["ready", "explaining", "labelling", "failed"]
    job_id: str | None
    completed: int | None = Field(ge=0)
    total: int | None = Field(ge=0)
    clause_count: int = Field(ge=0)
    explained_count: int = Field(ge=0)
    labelled_count: int = Field(ge=0)
    flagged_count: int = Field(ge=0)
    error: JobError | None = None
    retry_action: Literal["explain", "classify"] | None = None
