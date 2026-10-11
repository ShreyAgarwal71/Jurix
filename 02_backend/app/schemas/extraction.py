from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator


class ExtractedFact(BaseModel):
    """One reported fact that the user can review and edit."""

    model_config = ConfigDict(extra="forbid")

    id: Annotated[str, StringConstraints(min_length=1, strict=True)]
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, strict=True)]


class ExtractionResponse(BaseModel):
    """Facts returned for a saved research request."""

    model_config = ConfigDict(extra="forbid")

    query_id: Annotated[str, StringConstraints(min_length=1, strict=True)]
    facts: list[ExtractedFact]
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."


class ConfirmFactsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    facts: list[ExtractedFact] = Field(min_length=1)

    @field_validator("facts")
    @classmethod
    def unique_ids(cls, facts: list[ExtractedFact]) -> list[ExtractedFact]:
        if len({fact.id for fact in facts}) != len(facts):
            raise ValueError("Each fact must have a unique ID.")
        return facts


class ModelFacts(BaseModel):
    """Provider output; IDs and the disclaimer are assigned by our server."""

    model_config = ConfigDict(extra="forbid")

    facts: list[
        Annotated[
            str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500, strict=True)
        ]
    ] = Field(max_length=12)
