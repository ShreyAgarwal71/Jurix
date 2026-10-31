from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    StringConstraints,
    field_serializer,
)

from app.schemas.clauses import ClauseResponse

DocumentTitle = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=120,
        strict=True,
    ),
]


class PasteDocumentRequest(BaseModel):
    """User-supplied fields for a pasted document."""

    model_config = ConfigDict(extra="forbid")

    title: DocumentTitle = "Pasted document"
    text: Annotated[str, StringConstraints(strict=True)]


class DocumentResponse(BaseModel):
    """Stored document data returned to its owner."""

    model_config = ConfigDict(extra="forbid")

    document_id: str
    title: str
    kind: Literal["upload", "paste"]
    format: Literal["pdf", "docx", "txt", "text"]
    file_name: str | None
    size_bytes: int | None
    character_count: int
    text: str
    status: Literal["ready"]
    created_at: AwareDatetime
    updated_at: AwareDatetime
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."
    clause_count: int
    clauses: list[ClauseResponse]

    @field_serializer("created_at", "updated_at", when_used="json")
    def serialize_timestamp(self, value: datetime) -> str:
        return value.astimezone(UTC).isoformat().replace("+00:00", "Z")
