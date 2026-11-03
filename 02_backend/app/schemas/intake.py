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


Description = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=20,
        max_length=2000,
        strict=True,
    ),
]


class IntakeRequest(BaseModel):
    """Only the fields a user may supply when creating a research request."""

    model_config = ConfigDict(extra="forbid")

    jurisdiction: Jurisdiction
    issue_category: IssueCategory
    description: Description


class IntakeResponse(BaseModel):
    """The public result of creating an intake."""

    model_config = ConfigDict(extra="forbid")

    query_id: Annotated[str, StringConstraints(min_length=1, strict=True)]
    jurisdiction: Jurisdiction
    issue_category: IssueCategory
    description: Description
    facts_status: Literal["not_extracted"] = "not_extracted"
    created_at: AwareDatetime
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."

    @field_serializer("created_at", when_used="json")
    def serialize_created_at(self, value: datetime) -> str:
        return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


class IntakeReadResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query_id: str
    jurisdiction: Jurisdiction
    issue_category: IssueCategory
    description: str
    facts_status: Literal[
        "not_extracted",
        "ready_for_review",
        "needs_detail",
        "confirmed",
    ]
    facts_revision: int
    facts: list[ExtractedFact]
    clarifying_questions: list[str]
    urgency: UrgencyResponse = Field(default_factory=UrgencyResponse)
    broadened_from_query_id: str | None
    created_at: AwareDatetime
    updated_at: AwareDatetime
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."

    @field_serializer("created_at", "updated_at", when_used="json")
    def serialize_timestamp(self, value: datetime) -> str:
        return value.astimezone(UTC).isoformat().replace("+00:00", "Z")