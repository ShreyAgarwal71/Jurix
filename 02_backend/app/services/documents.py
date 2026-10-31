from pathlib import PurePosixPath

from fastapi import HTTPException
from pydantic import TypeAdapter
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.models.clause import Clause
from app.models.documents import Document
from app.schemas.documents import (
    DocumentListResponse,
    DocumentSummary,
    DocumentTitle,
    PasteDocumentRequest,
)
from app.services.clause_splitting import split_clauses
from app.services.document_processing import extract_document_with_timeout

MAX_PASTE_CHARACTERS = 100_000
MAX_FILE_BYTES = 20_000_000
SUPPORTED_FILE_FORMATS = {"pdf", "docx", "txt"}


def normalize_document_text(text: str) -> str:
    """Remove a leading BOM and normalize line endings."""
    return text.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")


def save_document_with_clauses(
    db: Session,
    document: Document,
) -> Document:
    """Save a new document and its clauses together."""
    split_results = split_clauses(document.text, document.extraction_layout)

    if not split_results:
        raise HTTPException(422, detail="empty_document")

    try:
        db.add(document)
        db.flush()

        for result in split_results:
            db.add(
                Clause(
                    document_id=document.id,
                    position=result.position,
                    heading=result.heading,
                    text=result.text,
                    start_char=result.start_char,
                    end_char=result.end_char,
                    structure={
                        "heading_path": list(result.heading_path),
                        "section_position": result.section_position,
                        "is_continuation": result.is_continuation,
                    },
                )
            )

        db.commit()
        db.refresh(document)

    except Exception:
        db.rollback()
        raise

    return document


def create_pasted_document(
    db: Session,
    user_id: str,
    request: PasteDocumentRequest,
) -> Document:
    """Validate, normalize, and save a pasted document."""
    if len(request.text) > MAX_PASTE_CHARACTERS:
        raise HTTPException(
            status_code=422,
            detail="paste_too_long",
        )

    text = normalize_document_text(request.text)

    if not text.strip():
        raise HTTPException(
            status_code=422,
            detail="empty_document",
        )

    if "\x00" in text:
        raise HTTPException(
            status_code=422,
            detail="document_unreadable",
        )

    document = Document(
        user_id=user_id,
        title=request.title,
        kind="paste",
        format="text",
        file_name=None,
        size_bytes=None,
        character_count=len(text),
        text=text,
        status="ready",
    )

    return save_document_with_clauses(db, document)


def create_uploaded_document(
    db: Session,
    user_id: str,
    content: bytes,
    file_name: str,
    title: str | None = None,
) -> Document:
    """Validate an uploaded file, extract its text, and save it."""
    if len(content) > MAX_FILE_BYTES:
        raise HTTPException(413, detail="file_too_large")

    if not content:
        raise HTTPException(422, detail="empty_document")

    # Handle both Unix and Windows path separators.
    safe_name = file_name.replace("\\", "/").rsplit("/", 1)[-1]

    if (
        not safe_name.strip()
        or len(safe_name) > 255
        or any(ord(character) < 32 for character in safe_name)
    ):
        raise HTTPException(422, detail="invalid_file_name")

    file_path = PurePosixPath(safe_name)
    file_format = file_path.suffix.lower().removeprefix(".")

    if file_format not in SUPPORTED_FILE_FORMATS:
        raise HTTPException(415, detail="unsupported_file_type")

    # Recognize obvious content/extension mismatches.
    looks_like_pdf = content.startswith(b"%PDF-")
    looks_like_zip = content.startswith((b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08"))

    if file_format == "pdf" and not looks_like_pdf:
        raise HTTPException(415, detail="unsupported_file_type")

    if file_format == "docx" and not looks_like_zip:
        raise HTTPException(415, detail="unsupported_file_type")

    if file_format == "txt" and (looks_like_pdf or looks_like_zip):
        raise HTTPException(415, detail="unsupported_file_type")

    if title is None:
        document_title = file_path.stem.strip()[:120] or "Uploaded document"
    else:
        document_title = TypeAdapter(DocumentTitle).validate_python(title)

    extracted = extract_document_with_timeout(content, file_format)
    if file_format == "pdf" and extracted.layout is None:
        raise HTTPException(503, detail="document_worker_unavailable")
    text = normalize_document_text(extracted.text)

    if not text.strip():
        raise HTTPException(422, detail="no_readable_text")

    if "\x00" in text:
        raise HTTPException(422, detail="document_unreadable")

    document = Document(
        user_id=user_id,
        title=document_title,
        extraction_layout=extracted.layout.model_dump() if extracted.layout else None,
        kind="upload",
        format=file_format,
        file_name=safe_name,
        size_bytes=len(content),
        character_count=len(text),
        text=text,
        status="ready",
    )

    return save_document_with_clauses(db, document)


def get_document_with_clauses(
    db: Session,
    user_id: str,
    document_id: str,
) -> tuple[Document, list[Clause]]:
    """Load an owned document and its saved clauses."""
    document = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.user_id == user_id,
        )
    )

    if document is None:
        raise HTTPException(
            404,
            detail="document_not_found",
        )

    clauses = list(
        db.scalars(
            select(Clause).where(Clause.document_id == document.id).order_by(Clause.position)
        ).all()
    )

    return document, clauses


def backfill_document_clauses(
    db: Session,
    document_id: str,
) -> int:
    """Create missing clauses for an existing document."""
    try:
        document = db.scalar(select(Document).where(Document.id == document_id).with_for_update())

        if document is None:
            raise HTTPException(404, detail="document_not_found")

        existing_clause_id = db.scalar(
            select(Clause.id).where(Clause.document_id == document.id).limit(1)
        )

        if existing_clause_id is not None:
            db.commit()
            return 0

        split_results = split_clauses(document.text, document.extraction_layout)

        if not split_results:
            raise HTTPException(422, detail="empty_document")

        for result in split_results:
            db.add(
                Clause(
                    document_id=document.id,
                    position=result.position,
                    heading=result.heading,
                    text=result.text,
                    start_char=result.start_char,
                    end_char=result.end_char,
                    structure={
                        "heading_path": list(result.heading_path),
                        "section_position": result.section_position,
                        "is_continuation": result.is_continuation,
                    },
                )
            )

        db.commit()
        return len(split_results)

    except Exception:
        db.rollback()
        raise


def list_documents(
    db: Session,
    user_id: str,
    limit: int = 50,
    cursor: str | None = None,
) -> DocumentListResponse:
    """List owned document metadata, newest first."""
    if not 1 <= limit <= 100:
        raise HTTPException(422, detail="validation_error")

    clause_count = (
        select(func.count(Clause.id))
        .where(Clause.document_id == Document.id)
        .correlate(Document)
        .scalar_subquery()
    )

    statement = select(
        Document.id.label("document_id"),
        Document.title,
        Document.kind,
        Document.format,
        Document.file_name,
        Document.size_bytes,
        Document.character_count,
        Document.status,
        Document.created_at,
        Document.updated_at,
        clause_count.label("clause_count"),
    ).where(Document.user_id == user_id)

    if cursor is not None:
        anchor = db.execute(
            select(Document.created_at, Document.id).where(
                Document.id == cursor,
                Document.user_id == user_id,
            )
        ).first()

        if anchor is None:
            raise HTTPException(422, detail="invalid_cursor")

        statement = statement.where(
            or_(
                Document.created_at < anchor.created_at,
                and_(
                    Document.created_at == anchor.created_at,
                    Document.id > anchor.id,
                ),
            )
        )

    rows = (
        db.execute(
            statement.order_by(Document.created_at.desc(), Document.id.asc()).limit(limit + 1)
        )
        .mappings()
        .all()
    )

    has_more = len(rows) > limit
    page = rows[:limit]

    return DocumentListResponse(
        documents=[DocumentSummary(**row) for row in page],
        next_cursor=page[-1]["document_id"] if has_more else None,
    )
