import logging
import math
from collections.abc import Mapping
from uuid import uuid4

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from starlette.exceptions import HTTPException
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from app.ai.client import ModelUnavailableError

log = logging.getLogger(__name__)

RETRYABLE_STATUSES = (429, 502, 503, 504)


def error_response(
    status: int,
    code: str,
    message: str,
    details: list | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        headers=headers,
        content={
            "error": {
                "code": code,
                "message": message,
                "retryable": status in RETRYABLE_STATUSES,
                "details": details or [],
            },
            "request_id": str(uuid4()),
            "disclaimer": "Research, not legal advice.",
        },
    )


ERROR_MESSAGES = {
    "deletion_confirmation_required": "Type DELETE to confirm account deletion.",
    "account_deletion_failed": "Deletion did not complete, nothing was removed. Try again.",
    "account_deletion_pending": "Account deletion is still being completed. Check again shortly.",
    "cannot_broaden_request": (
        "Run a federal-only search with confirmed facts and no relevant results before broadening."
    ),
    "stale_retrieval": (
        "Your reviewed facts changed. Run the search again before generating an answer."
    ),
    "facts_not_ready": "Extract facts before confirming them.",
    "facts_already_confirmed": (
        "These facts are already confirmed. Start a new request to extract again."
    ),
    "invalid_fact_id": "Confirm only facts from this request’s current extracted list.",
    "model_unavailable": "The model is temporarily unavailable. Try again later.",
    "extraction_timeout": "Fact extraction timed out. Try again.",
    "extraction_invalid_output": "Fact extraction returned an invalid response. Try again.",
    "description_needs_detail": (
        "Add concrete details about what happened, then submit a new request."
    ),
    "intake_not_found": "Research request not found.",
    "retrieval_not_found": "Retrieval not found.",
    "query_not_found": "Research request not found.",
    "facts_not_confirmed": "Confirm the facts of this request before searching.",
    "no_retrieval_results": ("No relevant sources were found, so there is nothing to answer from."),
    "generation_invalid_output": "Answer generation returned an invalid response. Try again.",
    "generation_timeout": "Answer generation timed out. Try again.",
    "validation_unavailable": "Citation checking is temporarily unavailable. Try again.",
    "answer_not_found": "Answer not found.",
    "terms_acceptance_required": "Accept the current research terms to continue.",
    "terms_version_changed": "The terms changed. Reload and review the current version.",
    "terms_unavailable": "Terms are temporarily unavailable. Try again later.",
    "authentication_unavailable": "Sign-in verification is temporarily unavailable.",
    "email_claim_required": "Your session is missing an email address. Contact the team.",
    "email_already_registered": (
        "This email address is already linked to another Jurix profile. Contact the team to "
        "free it."
    ),
    "admin_required": "You don't have permission to do that.",
    "sample_not_found": "Sample opinion not found.",
    "paste_too_long": "Pasted text exceeds the 100,000-character limit. Try shorter text.",
    "empty_document": "Document text must not be blank.",
    "document_unreadable": "The document contains unreadable or unsupported text.",
    "file_too_large": "Upload failed: file over 20 MB. Try a smaller file.",
    "unsupported_file_type": (
        "Upload failed: unsupported file type. Choose a PDF, DOCX, or TXT file."
    ),
    "invalid_file_name": "Upload failed: the filename is invalid or exceeds 255 characters.",
    "no_readable_text": "No readable text was found in this file",
    "invalid_json": "The request body must contain valid JSON.",
    "invalid_document_form": (
        "Submit one file and, optionally, one title. "
        "Unexpected or duplicate fields are not allowed."
    ),
    "file_required": "Choose a PDF, DOCX, or TXT file to upload.",
    "unsupported_media_type": (
        "Use application/json for pasted text or multipart/form-data for a file upload."
    ),
    "document_request_too_large": (
        "The document request exceeds the 21 MB total limit. Upload a file no larger than 20 MB."
    ),
    "document_extraction_timeout": (
        "Text extraction exceeded the processing time limit. "
        "Try a simpler document or paste its text."
    ),
    "document_worker_unavailable": (
        "Document processing is temporarily unavailable. "
        "Try again after the extraction worker is available."
    ),
    "document_processing_failed": "Document processing failed unexpectedly.",
    "job_not_found": "Job not found.",
    "job_interrupted": "The server restarted while this job was running. Start it again.",
    "explanation_timeout": "Clause explanation timed out. Try again.",
    "explanation_invalid_output": "The explanations could not be read. Try again.",
    "explanation_check_failed": (
        "An explanation read as advice and was not kept. Continue explaining to try the "
        "remaining clauses."
    ),
    "answer_check_unavailable": "The advice check is temporarily unavailable. Try again.",
    "internal_error": (
        "Something went wrong on our side. Try again, and tell the team if it keeps happening."
    ),
    "document_not_found": "Document not found.",
    "clause_not_found": "Clause or question not found. Reopen the document.",
    # Matters and their items (US-01-F, US-04-F): the codes the services raise, so the
    # envelope names them instead of the generic request_failed.
    "matter_not_found": "Matter not found.",
    "matter_item_not_found": "Matter item not found.",
    "matter_item_source_not_found": "The item to save was not found.",
    "invalid_source_id": "The source id is invalid.",
    "invalid_cursor": "The list position is invalid. Refresh the list.",
    "matter_note_not_found": "Note not found.",
    "evaluation_not_found": "Evaluation run not found.",
    "classification_invalid_output": ("Clause labelling returned an invalid result. Try again."),
    "classification_timeout": "Clause labelling timed out. Try again.",
    "document_busy": (
        "This document is still processing. "
        "Wait for it to finish before starting another operation."
    ),
    "classification_scope_conflict": (
        "Labelling is already running in another jurisdiction. "
        "Wait for it to finish before changing jurisdiction."
    ),
}


def retry_after_headers(error: ModelUnavailableError) -> dict[str, str] | None:
    if error.retry_after is None:
        return None

    return {"Retry-After": str(math.ceil(error.retry_after))}


class UnhandledErrorMiddleware(BaseHTTPMiddleware):
    """Return the contract's error envelope from inside the CORS layer."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        try:
            return await call_next(request)
        except Exception as error:
            original = getattr(error, "orig", None)
            if getattr(original, "sqlstate", None) == "55000" and str(original).startswith(
                "account_deletion_pending"
            ):
                return error_response(
                    503, "account_deletion_pending", ERROR_MESSAGES["account_deletion_pending"]
                )

            log.exception("Unhandled error on %s %s", request.method, request.url.path)
            return error_response(
                500,
                "internal_error",
                ERROR_MESSAGES["internal_error"],
            )


async def validation_error_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    details = [
        {
            "field": ".".join(str(part) for part in error["loc"]),
            "message": error["msg"],
        }
        for error in exc.errors()
    ]

    unsupported = any(
        error["loc"] == ("body", "jurisdiction") and error["type"] == "enum"
        for error in exc.errors()
    )

    return error_response(
        422,
        "unsupported_jurisdiction" if unsupported else "validation_error",
        "Choose a supported jurisdiction." if unsupported else "Check the submitted fields.",
        details,
    )


async def http_error_handler(request: Request, exc: HTTPException) -> JSONResponse:
    if exc.status_code == 401:
        return error_response(
            401,
            "authentication_required",
            "Sign in to continue.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if isinstance(exc.detail, str) and exc.detail in ERROR_MESSAGES:
        return error_response(
            exc.status_code,
            exc.detail,
            ERROR_MESSAGES[exc.detail],
            headers=exc.headers,
        )

    return error_response(
        exc.status_code,
        "request_failed",
        "The request could not be completed.",
        headers=exc.headers,
    )
