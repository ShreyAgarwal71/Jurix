from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.schemas.cannot_answer import CannotAnswer
from app.schemas.statute_status import Timestamp

NO_RELEVANT_RESULTS_MESSAGE = "No relevant sources were found in the selected scope."


class RetrieveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query_id: Annotated[str, StringConstraints(min_length=1, strict=True)]


class RetrievalHit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rank: int
    source_id: str
    source_type: Literal["case", "statute"]
    title: str
    citation: str
    jurisdiction: str
    source_name: str
    source_url: str
    excerpt: str
    court: str | None
    decision_date: date | None
    code_title: str | None
    section: str | None
    effective_date: date | None
    corpus_refreshed_at: Timestamp
    # What the source's text is current through (current_through() in app/services/sources.py).
    # It has a default so that retrievals stored before the field existed still load.
    current_through: str | None = None
    score: float
    vector_rank: int | None = None
    keyword_rank: int | None = None
    matched_by: list[Literal["vector", "keyword"]] = []


class RetrieveResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    retrieval_id: str
    query_id: str
    facts_revision: int
    status: Literal["results_found", "no_relevant_results"]
    jurisdiction: str
    issue_category: str
    hits: list[RetrievalHit]
    message: str | None = None
    cannot_answer: CannotAnswer | None = None
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."
    case_treatment_notice: Literal[
        "Jurix does not verify whether a cited case has been overruled or superseded."
    ] = "Jurix does not verify whether a cited case has been overruled or superseded."


class ConfirmedQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query_id: str
    jurisdiction: str
    issue_category: str
    description: str
    created_at: Timestamp
    latest_retrieval_id: str | None = None
    latest_answer_id: str | None = None
    answer_status: Literal[
        "not_requested",
        "pending",
        "answered",
        "no_answer",
        "failed",
    ] = "not_requested"
    cannot_answer: CannotAnswer | None = None


class ConfirmedQueriesResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    queries: list[ConfirmedQuery]
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."
