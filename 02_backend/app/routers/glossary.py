from fastapi import APIRouter
from sqlalchemy import select

from app.core.db import DbSession
from app.models.glossary_term import GlossaryTerm
from app.schemas.glossary import GlossaryEntry, GlossaryResponse

router = APIRouter(prefix="/glossary", tags=["glossary"])


# Public, like GET /terms/current: the glossary is general information, so no sign-in is needed.
@router.get("", response_model=GlossaryResponse)
def get_glossary(db: DbSession) -> GlossaryResponse:
    rows = db.scalars(select(GlossaryTerm)).all()
    # Sorted here in Python, so the order does not depend on the database's collation.
    rows = sorted(rows, key=lambda row: row.term.lower())
    return GlossaryResponse(
        terms=[
            GlossaryEntry(term=row.term, definition=row.definition, see_also=row.see_also)
            for row in rows
        ]
    )
