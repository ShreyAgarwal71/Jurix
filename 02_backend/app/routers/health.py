from fastapi import APIRouter, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.db import DbSession

router = APIRouter()


@router.get("/health")
def health(db: DbSession) -> dict[str, str]:
    try:
        pgvector_version = db.execute(
            text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
        ).scalar()
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Database unreachable") from exc
    if pgvector_version is None:
        raise HTTPException(
            status_code=503, detail="pgvector extension missing; run `alembic upgrade head`"
        )
    return {"status": "ok", "database": "ok", "pgvector": pgvector_version}
