# The request and response of POST /research/retrieve (03_documents/05 API Contract.md,
# section 4), and GET /research/queries, which lists the searches a user can retrieve for.
#
# They keep the contract's conventions: snake_case, ids as strings, dates as YYYY-MM-DD,
# timestamps in UTC ending in Z (null when unknown), the disclaimer and the case treatment
# notice. Three optional fields of a hit are not in the contract: vector_rank, keyword_rank and
# matched_by say how fusion found the hit, so /research/results can show it (acceptance
# criterion 1). The contract allows added optional fields; a client written to it can ignore
# them.

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.schemas.statute_status import Timestamp

NO_RELEVANT_RESULTS_MESSAGE = "No relevant sources were found in the selected scope."


# The body of POST /research/retrieve.
class RetrieveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query_id: Annotated[str, StringConstraints(min_length=1, strict=True)]


# One retrieved passage: a chunk of law.case_law_chunks or law.statute_chunks.
# For a case, court and decision_date are set and the statute fields are null; for a statute
# the reverse (contract).
class RetrievalHit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rank: int  # 1 for the best hit
    source_id: str
    source_type: Literal["case", "statute"]
    title: str  # the case name, or the section heading
    citation: str
    jurisdiction: str
    source_name: str  # the court, or the code ("Indiana Code", "United States Code")
    source_url: str
    excerpt: str  # the exact stored chunk, never a summary
    court: str | None
    decision_date: date | None
    code_title: str | None
    section: str | None
    effective_date: date | None
    corpus_refreshed_at: Timestamp
    score: float  # the fused ranking score: not a probability or a confidence
    # not in the contract (see the top of this file)
    vector_rank: int | None = None
    keyword_rank: int | None = None
    matched_by: list[Literal["vector", "keyword"]] = []


# The whole response. With no_relevant_results, hits is empty and message is the contract's.
class RetrieveResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    retrieval_id: str
    query_id: str
    facts_revision: int
    status: Literal["results_found", "no_relevant_results"]
    jurisdiction: str
    issue_category: str
    hits: list[RetrievalHit]
    message: str | None = None  # only with no_relevant_results
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."
    case_treatment_notice: Literal[
        "Jurix does not verify whether a cited case has been overruled or superseded."
    ] = "Jurix does not verify whether a cited case has been overruled or superseded."


# One of the user's searches whose facts are confirmed, so retrieval can run on it.
# Used in: ConfirmedQueriesResponse
class ConfirmedQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query_id: str
    jurisdiction: str
    issue_category: str
    description: str
    created_at: Timestamp


# The response of GET /research/queries: the user's confirmed searches, newest first.
class ConfirmedQueriesResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    queries: list[ConfirmedQuery]
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."
