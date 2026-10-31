from pydantic import BaseModel, ConfigDict, Field


class ClauseResponse(BaseModel):
    """A stored clause returned to the document's owner."""

    model_config = ConfigDict(extra="forbid")

    clause_id: str
    position: int = Field(ge=1)
    heading: str | None
    text: str
    start_char: int = Field(ge=0)
    end_char: int = Field(gt=0)
