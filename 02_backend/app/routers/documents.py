import json
from typing import Annotated, Literal, cast

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.auth import ResearchUser
from app.core.db import DbSession
from app.schemas.clauses import ClauseResponse
from app.schemas.documents import (
    DocumentListResponse,
    DocumentResponse,
    PasteDocumentRequest,
    RenameDocumentRequest,
)
from app.services.classifications import (
    classification_progress,
    risks_by_clause,
)
from app.services.clause_law import law_lookups_by_clause
from app.services.document_stages import document_stages
from app.services.documents import (
    MAX_FILE_BYTES,
    create_pasted_document,
    create_uploaded_document,
    delete_document,
    get_document_with_clauses,
    list_documents,
    rename_document,
)
from app.services.explanations import explanation_progress, explanations_by_clause
from app.services.feedback import my_feedback

router = APIRouter(prefix="/documents", tags=["documents"])

READ_CHUNK_BYTES = 64 * 1024


@router.delete("/{document_id}", status_code=204)
def remove_document(
    document_id: str,
    user_id: ResearchUser,
    db: DbSession,
) -> Response:
    delete_document(db, user_id, document_id)
    return Response(status_code=204)


@router.patch("/{document_id}", response_model=DocumentResponse)
def patch_document(
    document_id: str,
    request: RenameDocumentRequest,
    user_id: ResearchUser,
    db: DbSession,
) -> DocumentResponse:
    rename_document(db, user_id, document_id, request)
    return build_document_response(db, user_id, document_id)


def build_document_response(
    db: Session,
    user_id: str,
    document_id: str,
) -> DocumentResponse:
    """Build a response from an owned document and its stored clauses."""
    document, clauses = get_document_with_clauses(
        db,
        user_id,
        document_id,
    )
    risks = risks_by_clause(db, document.id)
    risk_progress = classification_progress(
        db,
        user_id,
        document.id,
        total=len(clauses),
        flagged=len(risks),
    )
    law_lookups = {}
    if risk_progress.jurisdiction is not None:
        law_lookups = law_lookups_by_clause(
            db,
            document.id,
            risk_progress.jurisdiction,
        )
    found = explanations_by_clause(db, document.id)
    for explanation in found.values():
        if explanation.explanation_id:
            explanation.my_feedback = my_feedback(
                db, user_id, "explanation", explanation.explanation_id
            )
    progress = explanation_progress(
        db, user_id, document.id, total=len(clauses), explained=len(found)
    )

    return DocumentResponse(
        document_id=document.id,
        title=document.title,
        kind=cast(Literal["upload", "paste"], document.kind),
        format=cast(
            Literal["pdf", "docx", "txt", "text"],
            document.format,
        ),
        file_name=document.file_name,
        size_bytes=document.size_bytes,
        character_count=document.character_count,
        text=document.text,
        status=cast(Literal["ready"], document.status),
        created_at=document.created_at,
        updated_at=document.updated_at,
        clause_count=len(clauses),
        stage=document_stages(db, user_id, [document.id])[document.id],
        clauses=[
            ClauseResponse(
                clause_id=clause.id,
                position=clause.position,
                heading=clause.heading,
                text=clause.text,
                start_char=clause.start_char,
                end_char=clause.end_char,
                **(clause.structure or {}),
                explanation=found.get(clause.id),
                risk=risks.get(clause.id),
                law_lookup=law_lookups.get(clause.id),
            )
            for clause in clauses
        ],
        explanation_progress=progress,
        classification_progress=risk_progress,
    )


async def read_upload(file: UploadFile) -> bytes:
    """Read a file without collecting more than the allowed limit."""
    content = bytearray()

    while True:
        remaining = MAX_FILE_BYTES - len(content)

        chunk = await file.read(min(READ_CHUNK_BYTES, remaining + 1))

        if not chunk:
            break

        if len(content) + len(chunk) > MAX_FILE_BYTES:
            raise HTTPException(413, detail="file_too_large")

        content.extend(chunk)

    return bytes(content)


@router.post(
    "",
    response_model=DocumentResponse,
    status_code=201,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": PasteDocumentRequest.model_json_schema(),
                },
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "required": ["file"],
                        "additionalProperties": False,
                        "properties": {
                            "file": {
                                "type": "string",
                                "format": "binary",
                                "description": ("PDF, DOCX, or TXT; maximum 20,000,000 bytes."),
                            },
                            "title": {
                                "type": "string",
                                "minLength": 1,
                                "maxLength": 120,
                                "description": "Optional document title.",
                            },
                        },
                    },
                },
            },
        },
    },
)
async def post_document(
    request: Request,
    user_id: ResearchUser,
    db: DbSession,
) -> DocumentResponse:
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()

    try:
        if content_type == "application/json":
            try:
                payload = await request.json()
            except (json.JSONDecodeError, UnicodeDecodeError):
                raise HTTPException(
                    422,
                    detail="invalid_json",
                ) from None

            paste_request = PasteDocumentRequest.model_validate(payload)

            document = await run_in_threadpool(
                create_pasted_document,
                db,
                user_id,
                paste_request,
            )

        elif content_type == "multipart/form-data":
            async with request.form(
                max_files=1,
                max_fields=1,
                max_part_size=1024,
            ) as form:
                keys = [key for key, _ in form.multi_items()]

                if any(key not in {"file", "title"} for key in keys) or len(keys) != len(set(keys)):
                    raise HTTPException(
                        422,
                        detail="invalid_document_form",
                    )

                file = form.get("file")
                title = form.get("title")

                if not isinstance(file, UploadFile):
                    raise HTTPException(
                        422,
                        detail="file_required",
                    )

                if title is not None and not isinstance(title, str):
                    raise HTTPException(
                        422,
                        detail="invalid_document_form",
                    )

                content = await read_upload(file)

                document = await run_in_threadpool(
                    create_uploaded_document,
                    db,
                    user_id,
                    content,
                    file.filename or "",
                    title,
                )

        else:
            raise HTTPException(
                415,
                detail="unsupported_media_type",
            )

    except StarletteHTTPException as exc:
        if content_type == "multipart/form-data" and exc.status_code == 400:
            raise HTTPException(
                422,
                detail="invalid_document_form",
            ) from None

        raise

    except ValidationError as exc:
        errors = [
            {
                **error,
                "loc": ("body", *error["loc"]),
            }
            for error in exc.errors()
        ]
        raise RequestValidationError(errors) from None

    return await run_in_threadpool(
        build_document_response,
        db,
        user_id,
        document.id,
    )


@router.get(
    "",
    response_model=DocumentListResponse,
)
def get_documents(
    user_id: ResearchUser,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    cursor: Annotated[
        str | None,
        Query(min_length=1, max_length=64),
    ] = None,
) -> DocumentListResponse:
    return list_documents(
        db=db,
        user_id=user_id,
        limit=limit,
        cursor=cursor,
    )


@router.get(
    "/{document_id}",
    response_model=DocumentResponse,
)
def get_document(
    document_id: str,
    user_id: ResearchUser,
    db: DbSession,
) -> DocumentResponse:
    return build_document_response(
        db,
        user_id,
        document_id,
    )
