from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_serializer,
)

from app.schemas.extraction import ExtractedFact
from app.schemas.urgency import UrgencyResponse


class Jurisdiction(StrEnum):
    INDIANA = "US-IN"
    FEDERAL = "US-FED"


class IssueCategory(StrEnum):
    HOUSING = "housing"
    EMPLOYMENT = "employment"
    CONTRACTS = "contracts"
    OTHER = "other"


# Trim before checking length, so whitespace cannot satisfy the minimum.
Description = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=20, max_length=2000, strict=True)
]


class IntakeRequest(BaseModel):
    """Only the fields a user may supply when creating a research request."""

    model_config = ConfigDict(extra="forbid")

    jurisdiction: Jurisdiction
    issue_category: IssueCategory
    description: Description


class IntakeBaseResponse(BaseModel):
    """Fields shared by newly created and reopened research requests."""

    model_config = ConfigDict(extra="forbid")

    query_id: Annotated[str, StringConstraints(min_length=1, strict=True)]
    jurisdiction: Jurisdiction
    issue_category: IssueCategory
    description: Description
    created_at: AwareDatetime
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."

    @field_serializer("created_at", when_used="json")
    def serialize_created_at(self, value: datetime) -> str:
        """Use the contract's UTC timestamp format even if given another timezone."""
        return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


class IntakeResponse(IntakeBaseResponse):
    """A newly created intake has no extracted facts yet."""

    facts_status: Literal["not_extracted"] = "not_extracted"


class IntakeReadResponse(IntakeBaseResponse):
    """The current saved state of an owned research request."""

    facts_status: Literal[
        "not_extracted",
        "ready_for_review",
        "needs_detail",
        "confirmed",
    ] = "not_extracted"

    facts_revision: int = Field(ge=0)
    facts: list[ExtractedFact]
    clarifying_questions: list[str]
    urgency: UrgencyResponse
    updated_at: AwareDatetime

    @field_serializer("updated_at", when_used="json")
    def serialize_updated_at(self, value: datetime) -> str:
        return value.astimezone(UTC).isoformat().replace("+00:00", "Z")
