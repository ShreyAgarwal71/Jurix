import re
from typing import Annotated, Literal, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

RiskCategory = Literal[
    "mandatory_arbitration",
    "auto_renewal",
    "unilateral_amendment",
    "liability_waiver",
    "non_compete",
    "none",
]

ModelText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, strict=True),
]


class ModelRiskLabel(BaseModel):
    """One clause's classification returned by the model."""

    model_config = ConfigDict(extra="forbid")

    category: RiskCategory
    reason: ModelText
    quote: ModelText

    @model_validator(mode="after")
    def check_label(self) -> Self:
        if self.category == "none":
            if self.reason or self.quote:
                raise ValueError("A none result must have an empty reason and quote.")
            return self

        if not 1 <= len(self.reason.split()) <= 25:
            raise ValueError("A flagged clause requires a reason of 1 to 25 words.")

        if not self.quote:
            raise ValueError("A flagged clause requires a quote.")

        if not any(self.quote in span for span in re.findall(r'"([^"]+)"', self.reason)):
            raise ValueError("The reason must include the quote inside double quotes.")

        return self


class ClassifyDocumentRequest(BaseModel):
    """The scope selected when starting document classification."""

    model_config = ConfigDict(extra="forbid")

    jurisdiction: Literal["US-IN", "US-FED"]


class RiskResponse(BaseModel):
    """An accepted, stored risk label."""

    model_config = ConfigDict(extra="forbid", from_attributes=True)

    category: Literal[
        "mandatory_arbitration",
        "auto_renewal",
        "unilateral_amendment",
        "liability_waiver",
        "non_compete",
    ]
    reason: str
    created_at: AwareDatetime


class ClassificationProgress(BaseModel):
    """Persisted classification coverage and the latest job state."""

    model_config = ConfigDict(extra="forbid")

    status: Literal[
        "not_started",
        "queued",
        "running",
        "completed",
        "failed",
    ]
    job_id: str | None
    jurisdiction: Literal["US-IN", "US-FED"] | None
    labelled: int = Field(ge=0)
    flagged: int = Field(ge=0)
    total: int = Field(ge=0)
    law_completed: int = Field(ge=0)
    law_total: int = Field(ge=0)
