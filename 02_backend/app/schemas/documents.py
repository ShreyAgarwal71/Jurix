from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    StringConstraints,
    field_serializer,
    field_validator,
)

from app.schemas.classification import ClassificationProgress
from app.schemas.clauses import ClauseResponse
from app.schemas.document_stage import DocumentStage
from app.schemas.explanations import ExplanationProgress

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


class RenameDocumentRequest(BaseModel):
    """Only a trimmed title may be changed through the rename endpoint."""

    model_config = ConfigDict(extra="forbid")

    title: DocumentTitle

    @field_validator("title")
    @classmethod
    def reject_null_characters(cls, title: str) -> str:
        if "\x00" in title:
            raise ValueError("Title must not contain null characters.")
        return title


class DocumentSummary(BaseModel):
    """Document metadata used in lists."""

    model_config = ConfigDict(extra="forbid")

    document_id: str
    title: str
    kind: Literal["upload", "paste"]
    format: Literal["pdf", "docx", "txt", "text"]
    file_name: str | None
    size_bytes: int | None
    character_count: int
    status: Literal["ready"]
    created_at: AwareDatetime
    updated_at: AwareDatetime
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."
    clause_count: int
    stage: DocumentStage

    @field_serializer("created_at", "updated_at", when_used="json")
    def serialize_timestamp(self, value: datetime) -> str:
        return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


class DocumentResponse(DocumentSummary):
    """A complete document, including its text and clauses."""

    text: str
    clauses: list[ClauseResponse]
    explanation_progress: ExplanationProgress
    classification_progress: ClassificationProgress


class DocumentListResponse(BaseModel):
    """One page of the signed-in user's documents."""

    model_config = ConfigDict(extra="forbid")

    documents: list[DocumentSummary]
    next_cursor: str | None
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."
