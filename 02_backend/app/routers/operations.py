"""GET /operations/{job_id} (T-100): a model job's state as the contract's job envelope,
03_documents/05 API Contract.md section 17.

The job belongs to the research user who started it (ResearchUser, as for the research
routes); for anyone else its id is 404 job_not_found, as an unknown id is. Polling a failed job
is still 200: reading its state succeeded, and the envelope carries its error.
"""

from fastapi import APIRouter

from app.core.auth import ResearchUser
from app.core.db import DbSession
from app.schemas.operations import JobResponse
from app.services.jobs import envelope, get_job

router = APIRouter(prefix="/operations", tags=["operations"])


# user_id comes before db: a request without a token is refused with 401 before a database
# session is opened.
@router.get("/{job_id}", response_model=JobResponse)
def read_job(job_id: str, user_id: ResearchUser, db: DbSession) -> JobResponse:
    """The job's envelope, its wait estimate recomputed for this poll."""
    return envelope(get_job(db, user_id, job_id))
