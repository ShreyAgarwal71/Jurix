from typing import Annotated, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.schemas.intake import Jurisdiction

MatterStatus = Literal["open", "archived"]

MatterName = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=200,
        strict=True,
    ),
]

Tag = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=50,
        strict=True,
    ),
]

ResearchQueryId = Annotated[
    str,
    StringConstraints(min_length=1, max_length=64, strict=True),
]


class MatterCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: MatterName | None = None
    description: str | None = None
    jurisdiction: Jurisdiction | None = None
    status: MatterStatus = "open"
    tags: list[Tag] = Field(default_factory=list)
    research_query_id: ResearchQueryId | None = None

    @model_validator(mode="after")
    def require_name_or_research_query(self):
        if self.name is None and self.research_query_id is None:
            raise ValueError("A name is required")
        return self


class MatterUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: MatterName | None = None
    description: str | None = None
    jurisdiction: Jurisdiction | None = None
    status: MatterStatus | None = None
    tags: list[Tag] | None = None

    @field_validator("name", "status", "tags")
    @classmethod
    def reject_explicit_null(cls, value):
        # Omission means "leave unchanged"; explicit null is invalid
        # for these non-nullable database columns.
        if value is None:
            raise ValueError("This field cannot be null")
        return value


class MatterResponse(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        from_attributes=True,
    )

    id: str
    name: str
    description: str | None
    jurisdiction: Jurisdiction | None
    status: MatterStatus
    tags: list[str]
    research_query_id: str | None
    created_at: AwareDatetime
    updated_at: AwareDatetime
