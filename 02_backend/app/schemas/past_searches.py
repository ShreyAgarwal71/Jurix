"""T-146 history fields and complete retrieval envelopes for rerun comparison."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.retrieval import ConfirmedQuery, RetrieveResponse


class SavedMatter(BaseModel):
    model_config = ConfigDict(extra="forbid")

    matter_id: str
    name: str


class OpenTarget(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["answer", "results", "intake"]
    resource_id: str


class PastSearch(ConfirmedQuery):
    description_first_line: str
    facts_status: str
    outcome: Literal["answered", "no_answer", "not_finished"]
    saved_in_matters: list[SavedMatter] = Field(default_factory=list)
    open_target: OpenTarget


class PastSearchesResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    queries: list[PastSearch]
    next_cursor: str | None = None
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."


class RetrievalChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str
    kind: Literal["moved", "appeared", "disappeared", "changed"]
    old_rank: int | None
    new_rank: int | None


class RetrievalComparison(BaseModel):
    model_config = ConfigDict(extra="forbid")

    unchanged: bool
    changes: list[RetrievalChange]


class RerunResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    original_retrieval: RetrieveResponse | None
    new_retrieval: RetrieveResponse
    comparison: RetrievalComparison
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."
