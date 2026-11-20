from pydantic import BaseModel, ConfigDict, Field

from app.schemas.classification import RiskResponse
from app.schemas.clause_law import ClauseLawResponse
from app.schemas.explanations import ExplanationResponse


class ClauseResponse(BaseModel):
    """A stored clause returned to the document's owner."""

    model_config = ConfigDict(extra="forbid")

    clause_id: str
    position: int = Field(ge=1)
    heading: str | None
    text: str
    start_char: int = Field(ge=0)
    end_char: int = Field(gt=0)
    heading_path: list[str] = Field(default_factory=list)
    section_position: int | None = None
    is_continuation: bool = False
    explanation: ExplanationResponse | None = None
    risk: RiskResponse | None = None
    law_lookup: ClauseLawResponse | None = None
