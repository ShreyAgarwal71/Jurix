# The response of GET /admin/case-law-status (US-01-D, T-20).
#
# The endpoint isn't in the API contract (03_documents/05 API Contract.md), but it follows its
# conventions: snake_case names, UTC timestamps ending in Z (null when unknown), ids as strings,
# and the disclaimer. Because it shows case names it also carries the case treatment notice,
# which the contract requires on every response that displays cases.
# It mirrors GET /admin/statute-status (Noah's app/schemas/statute_status.py) so the two admin
# pages read the same way. The difference: statutes are broken down by source (which release of
# the code), case law by court, since every opinion comes from the same source (CourtListener).

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict

# Noah's timestamp type: must carry a time zone, written as "2026-10-03T03:25:01Z", or null.
# Shared so both admin pages write times exactly the same way.
from app.schemas.statute_status import KnownTimestamp, Timestamp


# What's stored for one court.
# Used in: JurisdictionStatus.courts
class CourtStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")

    court: str  # CourtListener's id, e.g. "indctapp"
    court_name: str  # "Indiana Court of Appeals"
    opinion_count: int
    chunk_count: int
    # The latest finish time among the runs whose chunks of this court are still stored, so a
    # run that saved nothing never shows up here. Null while none of those runs has finished.
    last_run_at: Timestamp


# What's stored for one jurisdiction, "US-IN" or "US-FED".
# Used in: CaseLawStatusResponse.jurisdictions
class JurisdictionStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")

    jurisdiction: str
    opinion_count: int  # distinct opinions; an opinion is stored as one or more chunks
    chunk_count: int  # rows of law.case_law_chunks
    courts: list[CourtStatus]


# One stored opinion, shown on the page so you can see real cases are there.
# Used in: CaseLawStatusResponse.samples
class SampleCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str  # the id of the opinion's first chunk, written as the contract writes ids
    jurisdiction: str
    title: str  # the case name
    citation: str  # "113 N.E.3d 611", or the docket-number fallback for newer opinions
    court_name: str
    decision_date: date  # never null: opinions without a date are skipped at ingestion
    source_url: str  # the opinion on courtlistener.com


# One ingestion run of the case-law corpus, from law.corpus_runs (acceptance criteria 3 and 6).
# Used in: CaseLawStatusResponse.recent_runs
class RecentRun(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: int
    corpus_type: str  # always "case_law" here
    source_name: str
    status: str  # "running", "succeeded" or "failed"
    started_at: Timestamp
    finished_at: Timestamp  # null while running
    records_added: int  # opinions saved, re-saved ones included
    records_skipped: int  # documents skipped (malformed, no text...)
    # T-131: opinions the run stored that were not stored before, and opinions removed (always
    # 0: case law is never removed); null when the run did not count them (a refresh counts).
    sections_added: int | None
    sections_removed: int | None
    current_through: str | None  # "October 14, 2026, the newest opinion's date"; null if unknown
    error: str | None  # why a failed run failed; null otherwise


# The whole response: the totals, one entry per jurisdiction, and the newest opinions.
# Built in: services/case_law_status.py
class CaseLawStatusResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    opinion_count: int
    chunk_count: int
    last_run_at: Timestamp  # the newest of the courts' last runs
    # T-132: when the newest succeeded refresh of case law finished (a run of the refresh
    # command, which counts its opinions; null until one has succeeded), and when the monthly
    # scheduled refresh runs next (the first of a month at 08:00 UTC).
    last_succeeded_at: Timestamp
    next_scheduled_at: KnownTimestamp
    jurisdictions: list[JurisdictionStatus]
    samples: list[SampleCase]
    recent_runs: list[RecentRun]  # newest first
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."
    case_treatment_notice: Literal[
        "Jurix does not verify whether a cited case has been overruled or superseded."
    ] = "Jurix does not verify whether a cited case has been overruled or superseded."


# ---- The ingestion check (acceptance criterion 2): app/ingestion/case_law/check.py ----------


# One stored sample opinion, for the page's dropdown.
class IngestionCheckSample(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    label: str


# The response of GET /admin/case-law-status/check-samples.
class IngestionCheckSamplesResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    samples: list[IngestionCheckSample]
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."


# One chunk a real run would save, without its embedding.
class ChunkPreview(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chunk_index: int
    tokens: int  # what the embedding model would read, heading included
    jurisdiction: str
    court_name: str
    decision_date: date
    citation: str
    source_url: str
    preview: str  # the first characters of the chunk's text


# What a real run would do with one sample: skip it (reason, detail) or save it (chunks).
class IngestionCheckResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sample_id: str
    label: str
    status: Literal["skipped", "would_save"]
    reason: str | None = None  # a skip reason of records.py, e.g. "no_text"
    detail: str | None = None  # what the reason means
    case_name: str | None = None
    chunks: list[ChunkPreview] = []
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."


# Every sample checked in order, like a run: GET /admin/case-law-status/check-all.
class IngestionCheckAllResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    results: list[IngestionCheckResult]
    checked: int
    skipped: int
    would_save: int
    skip_reasons: dict[str, int]  # reason -> how many
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."


# ---- The test query (acceptance criterion 5): GET /admin/case-law-status/search ---------------


# One opinion the test query found.
class CaseLawSearchHit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str  # the best-matching chunk
    title: str
    citation: str
    court_name: str
    decision_date: date
    source_url: str
    words_matched: int  # how many different query words the chunk contains
    excerpt: str  # the start of the best-matching chunk


# The response of GET /admin/case-law-status/search.
class CaseLawSearchResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str
    hits: list[CaseLawSearchHit]
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."
    case_treatment_notice: Literal[
        "Jurix does not verify whether a cited case has been overruled or superseded."
    ] = "Jurix does not verify whether a cited case has been overruled or superseded."
