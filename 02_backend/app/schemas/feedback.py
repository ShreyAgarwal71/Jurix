from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    StringConstraints,
    field_validator,
    model_validator,
)

TargetType = Literal["answer", "explanation"]
Rating = Literal["up", "down"]

Reason = Literal[
    "wrong_or_outdated_law",
    "hard_to_understand",
    "missing_something_important",
    "not_about_my_situation",
    "other",
]

REASONS = {
    "wrong_or_outdated_law": "Wrong or outdated law",
    "hard_to_understand": "Hard to understand",
    "missing_something_important": "Missing something important",
    "not_about_my_situation": "Not about my situation",
    "other": "Other",
}


class FeedbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_type: TargetType
    target_id: Annotated[
        str,
        StringConstraints(strict=True, min_length=1, max_length=64),
    ]
    rating: Rating
    reason: Reason | None = None
    comment: (
        Annotated[
            str,
            StringConstraints(
                strict=True,
                strip_whitespace=True,
                max_length=500,
            ),
        ]
        | None
    ) = None

    @field_validator("comment", "target_id")
    @classmethod
    def no_nul(cls, value):
        if value is not None and "\x00" in value:
            raise ValueError("NUL characters are not allowed.")
        return value or None

    @model_validator(mode="after")
    def rating_fields(self):
        if self.rating == "down" and self.reason is None:
            raise ValueError("Reason is required for a down rating.")

        if self.rating == "up":
            self.reason = None
            self.comment = None

        return self


class FeedbackResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    feedback_id: str
    target_type: TargetType
    target_id: str
    rating: Rating
    reason: Reason | None
    comment: str | None
    created_at: datetime
    updated_at: datetime
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."
