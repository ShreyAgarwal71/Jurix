from fastapi import APIRouter, BackgroundTasks, Response

from app.core.auth import ResearchUser
from app.core.db import DbSession
from app.routers.documents import build_document_response
from app.schemas.classification import ClassifyDocumentRequest
from app.schemas.documents import DocumentResponse
from app.schemas.operations import JobResponse
from app.services.classifications import (
    classify_work,
    start_classification,
)
from app.services.jobs import envelope, run_job

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("/{document_id}/classify", response_model=None)
def classify_document(
    document_id: str,
    request: ClassifyDocumentRequest,
    user_id: ResearchUser,
    db: DbSession,
    background: BackgroundTasks,
    response: Response,
) -> DocumentResponse | JobResponse:
    """Start or resume classification of an owned document."""
    started = start_classification(
        db,
        user_id,
        document_id,
        request.jurisdiction,
    )

    if started is None:
        return build_document_response(db, user_id, document_id)

    job, created = started

    if created:
        background.add_task(run_job, job.id, classify_work)

    response.status_code = 202
    response.headers["Location"] = f"/operations/{job.id}"
    response.headers["Retry-After"] = "2"
    return envelope(job)
