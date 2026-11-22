"""The response of GET /admin/statute-status (US-02-D, T-33).

The endpoint is not in the API contract (03_documents/05 API Contract.md): Noah chose its path
and shape on 2026-10-07. It keeps the contract's conventions: snake_case names, UTC timestamps
with a Z and null when unknown, ids as opaque strings, and the disclaimer.
"""

from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, PlainSerializer


def contract_timestamp(value: datetime | None) -> str | None:
    """2026-10-03T03:25:01Z, the contract's format, whatever time zone the value carries."""
    if value is None:
        return None
    return value.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


# A moment that may be unknown. It must carry a time zone (corpus_runs stores zoned times, and
# astimezone() would read a naive time as the server's local time) and is written in the
# contract's format whenever a model is dumped as JSON, which is how a response is built.
Timestamp = Annotated[AwareDatetime | None, PlainSerializer(contract_timestamp, when_used="json")]
# The same for a moment that is always known, such as the next scheduled refresh.
KnownTimestamp = Annotated[AwareDatetime, PlainSerializer(contract_timestamp, when_used="json")]


class SourceStatus(BaseModel):
    """One source of a jurisdiction's text, named as law.corpus_runs.source_name names it.

    The name gives the site the text comes from and which release of it, as in
    "uscode.house.gov 119-102not101" or "iga.in.gov 2026". A jurisdiction can have several, for
    example when some titles came from an older release point.
    """

    model_config = ConfigDict(extra="forbid")

    source_name: str
    chunk_count: int
    # The latest finish time among the runs whose chunks of this source are still stored. A run
    # in progress counts once it finishes; null while none has finished.
    last_run_at: Timestamp


class JurisdictionStatus(BaseModel):
    """What is stored for one jurisdiction, "US-FED" or "US-IN"."""

    model_config = ConfigDict(extra="forbid")

    jurisdiction: str
    section_count: int  # distinct sections; a section is one or more chunks
    chunk_count: int  # rows of law.statute_chunks
    sources: list[SourceStatus]


class SampleSection(BaseModel):
    """A section that is stored, to show on the page that real law is there."""

    model_config = ConfigDict(extra="forbid")

    source_id: str  # the id of the section's first chunk, written as the contract writes ids
    jurisdiction: str
    citation: str  # "Ind. Code § 32-31-3-12"
    title: str  # the section's heading


class RefreshRun(BaseModel):
    """One statute run from law.corpus_runs, for the page's "Refresh runs" table (T-131)."""

    model_config = ConfigDict(extra="forbid")

    run_id: int
    source_name: str  # "uscode.house.gov 119-138", "iga.in.gov 2026"
    status: str  # "running", "succeeded" or "failed"
    started_at: Timestamp
    finished_at: Timestamp  # null while running
    # Sections the run stored that were not stored before, and sections it removed because the
    # source no longer has them; null when the run did not count them (any run but a refresh's).
    sections_added: int | None
    sections_removed: int | None
    current_through: str | None  # "release point 119-138 (November 3, 2026)"; null when unknown
    error: str | None  # why a failed run failed; null otherwise


class StatuteStatusResponse(BaseModel):
    """The whole response: the totals, one entry per jurisdiction, sample sections and the
    newest runs."""

    model_config = ConfigDict(extra="forbid")

    section_count: int
    chunk_count: int
    last_run_at: Timestamp  # the newest of the sources' last runs
    # When the newest succeeded refresh of the statutes finished (T-132): a run of the refresh
    # command, which counts its sections; null until one has succeeded.
    last_succeeded_at: Timestamp
    # When the monthly scheduled refresh runs next: the first of a month at 08:00 UTC.
    next_scheduled_at: KnownTimestamp
    jurisdictions: list[JurisdictionStatus]
    samples: list[SampleSection]
    recent_runs: list[RefreshRun]  # the newest statute runs, newest first
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."
