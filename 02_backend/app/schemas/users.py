# The request and response of GET and PATCH /users/me (US-04-A, T-75).

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StrictBool, StringConstraints, field_validator

from app.schemas.generation import AnswerStyle
from app.schemas.intake import Jurisdiction


# The display themes a user can pick.
class Theme(StrEnum):
    LIGHT = "light"
    DARK = "dark"
    SYSTEM = "system"


DisplayName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80, strict=True)
]


# The signed-in user's settings: the response of GET and PATCH /users/me.
class UserSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    email: str
    display_name: DisplayName | None
    default_jurisdiction: Jurisdiction | None
    theme: Theme
    walkthrough_seen: bool
    history_paused: bool
    answer_style: AnswerStyle
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."


# The body of PATCH /users/me: only the fields a user may change.
class UserSettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: DisplayName | None = None
    default_jurisdiction: Jurisdiction | None = None
    theme: Theme | None = None
    history_paused: StrictBool | None = None
    answer_style: AnswerStyle | None = None
    walkthrough_seen: bool | None = None

    @field_validator("display_name", "theme", "walkthrough_seen", "history_paused", "answer_style")
    @classmethod
    def not_null(cls, value):
        if value is None:
            raise ValueError("This field cannot be cleared.")
        return value
