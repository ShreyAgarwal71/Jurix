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
    extra: Mapping[str, object] | None = None,
) -> JSONResponse:
    # extra adds fields beside the standard four; the advice check uses it for its rules.
    return JSONResponse(
        status_code=status,
        headers=headers,
        content={
            "error": {
                "code": code,
                "message": message,
                "retryable": ERROR_RETRYABLE.get(code, status in RETRYABLE_STATUSES),
                "details": details or [],
                **(extra or {}),
            },
            "request_id": str(uuid4()),
            "disclaimer": "Research, not legal advice.",
        },
    )


ERROR_MESSAGES = {
    "problem_report_not_found": "Problem report not found. Refresh the reports list.",
    "feedback_target_not_found": "Feedback could not be saved because the answer or explanation is unavailable. Reopen the item.",
    "feedback_item_not_found": "The rated answer or explanation is no longer available. Return to the feedback list.",
    "research_query_busy": "This research request is still processing. Wait for it to finish, then try again.",
    "database_unavailable": "The database could not be reached. Try again.",
    "database_setup_required": (
        "Database setup is incomplete. Ask the project maintainer to apply the migrations."
    ),
    "deletion_confirmation_required": "Type DELETE to confirm account deletion.",
    "account_deletion_failed": "Deletion did not complete, nothing was removed. Try again.",
    "account_deletion_pending": "Account deletion is still being completed. Try again.",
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
    "extraction_timeout": "Fact extraction timed out. Try again.",
    "extraction_invalid_output": "Fact extraction returned an invalid response. Try again.",
    "description_needs_detail": (
        "Add concrete details about what happened, then submit a new request."
    ),
    "intake_not_found": "Research request not found. Open Past searches or start a new request.",
    "retrieval_not_found": "Search results not found. Open the research request and run the search again.",
    "query_not_found": "Research request not found. Open Past searches or start a new request.",
    "facts_not_confirmed": "Confirm the facts of this request before searching.",
    "no_retrieval_results": ("No relevant sources were found, so there is nothing to answer from."),
    "generation_invalid_output": "Answer generation returned an invalid response. Try again.",
    "generation_timeout": "Answer generation timed out. Try again.",
    "validation_unavailable": "Citation checking is temporarily unavailable. Try again.",
    "answer_not_found": "Answer not found. Open the research request to view its available results.",
    "terms_acceptance_required": "Accept the current research terms to continue.",
    "terms_version_changed": "The terms changed. Reload and review the current version.",
    "model_unavailable": "The model service is temporarily unavailable. Try again.",
    "terms_unavailable": "The research terms could not be loaded. Try again.",
    "authentication_unavailable": ("Sign-in verification is temporarily unavailable. Try again."),
    "email_claim_required": "Your session is missing an email address. Contact the team.",
    "email_already_registered": (
        "This email address is already linked to another Jurix profile. Contact the team to "
        "free it."
    ),
    "admin_required": "Administrator access is required. Return to a page available to your account.",
    "sample_not_found": "Sample opinion not found. Return to the case-law status page.",
    "paste_too_long": "Pasted text exceeds the 100,000-character limit. Try shorter text.",
    "empty_document": "Document text is blank. Paste text or choose another file.",
    "document_unreadable": (
        "Document text could not be read. Choose another file or paste its text."
    ),
    "file_too_large": "Upload failed: file over 20 MB. Try a smaller file.",
    "unsupported_file_type": (
        "Upload failed: unsupported file type. Choose a PDF, DOCX, or TXT file."
    ),
    "invalid_file_name": (
        "Upload failed: the filename is invalid or exceeds 255 characters. "
        "Rename the file with a shorter name and upload it again."
    ),
    "no_readable_text": (
        "No readable text was found in this file. "
        "Choose a file with selectable text or paste its text."
    ),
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
    "document_worker_unavailable": ("Document processing is temporarily unavailable. Try again."),
    "document_processing_failed": (
        "Document processing failed unexpectedly. Choose another file or paste its text."
    ),
    "job_not_found": "Processing job not found. Reopen the item to check its current status.",
    "job_interrupted": "Processing stopped because the server restarted. Try again.",
    "explanation_timeout": "Clause explanation timed out. Try again.",
    "explanation_invalid_output": "The explanations could not be read. Try again.",
    "explanation_check_failed": (
        "An explanation read as advice and was not kept. Continue explaining to try the "
        "remaining clauses."
    ),
    "answer_check_unavailable": "The advice check is temporarily unavailable. Try again.",
    "advice_language_detected": "This answer was flagged for advice-style wording and held back.",
    "internal_error": (
        "The request failed because of an unexpected server error. "
        "Report the problem using its reference."
    ),
    "document_not_found": "Document not found. Return to your documents list.",
    "clause_not_found": "Clause or question not found. Reopen the document.",
    # Matters and their items (US-01-F, US-04-F): the codes the services raise, so the
    # envelope names them instead of the generic request_failed.
    "matter_not_found": "Matter not found. Return to your matters list.",
    "matter_item_not_found": "Saved item not found. Reopen the matter to view its current contents.",
    "matter_item_source_not_found": "The item could not be saved because it is unavailable. Return to the source list and choose another item.",
    "invalid_source_id": "The source reference is invalid. Return to the results and choose a source.",
    "invalid_cursor": "The list position is invalid. Refresh the list.",
    "matter_note_not_found": "Note not found. Reopen the matter to view its current notes.",
    "evaluation_not_found": "Evaluation run not found. Return to the evaluation list.",
    "classification_invalid_output": ("Clause labelling returned an invalid result. Try again."),
    "classification_timeout": "Clause labelling timed out. Try again.",
    "clause_law_lookup_failed": "The law lookup could not finish. Try again.",
    "document_busy": (
        "This document is still processing. "
        "Wait for it to finish before starting another operation."
    ),
    "classification_scope_conflict": (
        "Labelling is already running in another jurisdiction. "
        "Wait for it to finish before changing jurisdiction."
    ),
    "research_query_not_found": (
        "Research request not found. Open Past searches or start a new request."
    ),
    "source_not_found": ("Source not found. Return to the results and choose another source."),
    "unsupported_jurisdiction": (
        "The selected jurisdiction is not supported. "
        "Choose Indiana + federal law or Federal law only."
    ),
    "authentication_required": "Sign in to continue.",
    "validation_error": "The submitted fields are invalid. Check them and submit again.",
    "request_failed": (
        "The request could not be completed. Return to the page and check your input."
    ),
    "invalid_content_length": (
        "The upload request has an invalid size header. Select the file again and retry the upload."
    ),
    "invalid_matter_item_type": (
        "This item type cannot be saved to a matter. Choose a supported item."
    ),
}

ERROR_RETRYABLE = dict.fromkeys(ERROR_MESSAGES, False)
ERROR_RETRYABLE.update(
    dict.fromkeys(
        {
            "database_unavailable",
            "account_deletion_failed",
            "account_deletion_pending",
            "model_unavailable",
            "extraction_timeout",
            "extraction_invalid_output",
            "generation_invalid_output",
            "generation_timeout",
            "validation_unavailable",
            "terms_unavailable",
            "authentication_unavailable",
            "document_worker_unavailable",
            "job_interrupted",
            "explanation_timeout",
            "explanation_invalid_output",
            "answer_check_unavailable",
            "classification_invalid_output",
            "classification_timeout",
            "clause_law_lookup_failed",
        },
        True,
    )
)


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
            if getattr(original, "sqlstate", None) in {"55000", "55006"}:
                for code, status in [
                    ("research_query_not_found", 404),
                    ("research_query_busy", 409),
                ]:
                    if str(original).startswith(code):
                        return error_response(status, code, ERROR_MESSAGES[code])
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
        error["loc"] == ("body", "jurisdiction") and error["type"] in {"enum", "literal_error"}
        for error in exc.errors()
    )

    code = "unsupported_jurisdiction" if unsupported else "validation_error"
    return error_response(422, code, ERROR_MESSAGES[code], details)


async def http_error_handler(request: Request, exc: HTTPException) -> JSONResponse:
    if exc.status_code == 401:
        return error_response(
            401,
            "authentication_required",
            ERROR_MESSAGES["authentication_required"],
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
        ERROR_MESSAGES["request_failed"],
        headers=exc.headers,
    )
