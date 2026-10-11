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
from app.schemas.statute_status import Timestamp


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


# The whole response: the totals, one entry per jurisdiction, and the newest opinions.
# Built in: services/case_law_status.py
class CaseLawStatusResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    opinion_count: int
    chunk_count: int
    last_run_at: Timestamp  # the newest of the courts' last runs
    jurisdictions: list[JurisdictionStatus]
    samples: list[SampleCase]
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."
    case_treatment_notice: Literal[
        "Jurix does not verify whether a cited case has been overruled or superseded."
    ] = "Jurix does not verify whether a cited case has been overruled or superseded."
