from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

UrgencyKind = Literal[
    "deadline",
    "court_date",
    "eviction_notice",
]

EvidenceText = Annotated[
    str,
    StringConstraints(
        min_length=1,
        max_length=2000,
        strict=True,
    ),
]


class ModelUrgencyFlag(BaseModel):
    """An urgency flag proposed by the extraction model."""

    model_config = ConfigDict(extra="forbid")

    kind: UrgencyKind
    evidence: EvidenceText


class UrgencyFlag(ModelUrgencyFlag):
    """A checked flag with its detection method."""

    detected_by: Literal["model", "phrase_fallback"]


class UrgencyResponse(BaseModel):
    """Urgency information returned to the frontend."""

    model_config = ConfigDict(extra="forbid")

    flags: list[UrgencyFlag] = Field(default_factory=list)
    dismissed: bool = False


class UrgencyDismissalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dismissed: Annotated[bool, Field(strict=True)]


class UrgencyDismissalResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query_id: str
    urgency: UrgencyResponse
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."
