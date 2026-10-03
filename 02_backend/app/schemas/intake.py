from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, StringConstraints, field_serializer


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


class IntakeResponse(BaseModel):
    """The public result of creating an intake; server-managed fields are included."""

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
        """Use the contract's UTC timestamp format even if given another timezone."""
        return value.astimezone(UTC).isoformat().replace("+00:00", "Z")
