from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

FactText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500, strict=True)
]
Identifier = Annotated[str, StringConstraints(min_length=1, strict=True)]


class ExtractedFact(BaseModel):
    """One reported fact that the user can review and edit."""

    model_config = ConfigDict(extra="forbid")
    fact_id: Identifier
    text: FactText


class ConfirmFactsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    facts: list[ExtractedFact] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def unique_ids(self) -> Self:
        if len({fact.fact_id for fact in self.facts}) != len(self.facts):
            raise ValueError("Each fact must have a unique ID.")
        return self


class ExtractionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query_id: Identifier
    status: Literal["ready_for_review", "needs_detail"]
    facts: list[ExtractedFact] = Field(max_length=20)
    clarifying_questions: list[FactText] = Field(max_length=3)
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."

    @model_validator(mode="after")
    def valid_review_state(self) -> Self:
        if self.status == "ready_for_review":
            ConfirmFactsRequest(facts=self.facts)
            if self.clarifying_questions:
                raise ValueError("Ready facts must not include clarifying questions.")
        elif self.facts or not self.clarifying_questions:
            raise ValueError("Needs-detail responses require questions and no facts.")
        return self


class ConfirmationResponse(ConfirmFactsRequest):
    query_id: Identifier
    facts_status: Literal["confirmed"] = "confirmed"
    facts_revision: int = Field(ge=1)
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."


class ModelFacts(BaseModel):
    """Provider supplies statements; the server assigns their IDs."""

    model_config = ConfigDict(extra="forbid")
    facts: list[FactText] = Field(max_length=20)
    clarifying_questions: list[FactText] = Field(max_length=3)

    @model_validator(mode="after")
    def facts_or_questions(self) -> Self:
        if bool(self.facts) == bool(self.clarifying_questions):
            raise ValueError("Return facts or clarifying questions, never both or neither.")
        return self
