"""POST /documents/{document_id}/explain (US-03-E, T-72): start explaining a document's clauses,
03_documents/05 API Contract.md sections 11 and 17.

The contract's rules, as this endpoint keeps them:
- A start answers 202 with the job envelope (GET /operations/{job_id} polls it), the headers
  Location: /operations/<job_id> and Retry-After: 2, and the job runs after the response
  (app/services/explanations.py, explain_work).
- When every clause already has an explanation, it answers 200 with the document's detail and
  makes no model call.
- A repeat while a job is queued or running answers with that same job; after a failed job, a
  new start makes a new job for the clauses still missing ("Continue explaining").
- Another user's document and an unknown id are the same 404 document_not_found, before any job.
"""

from fastapi import APIRouter, BackgroundTasks, Response

from app.core.auth import ResearchUser
from app.core.db import DbSession
from app.routers.documents import build_document_response
from app.schemas.documents import DocumentResponse
from app.schemas.operations import JobResponse
from app.services.explanations import explain_work, start_explanations
from app.services.jobs import envelope, run_job

router = APIRouter(prefix="/documents", tags=["documents"])


# user_id comes before db: a request without a token is refused with 401 before a database
# session is opened. response_model=None: the answer is one of two models, and FastAPI still
# dumps the returned one as JSON, its timestamps in UTC with "Z".
@router.post("/{document_id}/explain", response_model=None)
def explain_document(
    document_id: str,
    user_id: ResearchUser,
    db: DbSession,
    background: BackgroundTasks,
    response: Response,
) -> DocumentResponse | JobResponse:
    """Start or continue explaining the document's clauses; see the module's docstring."""
    started = start_explanations(db, user_id, document_id)
    if started is None:
        return build_document_response(db, user_id, document_id)
    job, created = started
    if created:
        background.add_task(run_job, job.id, explain_work)
    response.status_code = 202
    response.headers["Location"] = f"/operations/{job.id}"
    response.headers["Retry-After"] = "2"
    return envelope(job)
