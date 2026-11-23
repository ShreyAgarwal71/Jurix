# The app.glossary_terms table: one row per legal term the glossary explains (T-137).
#
# The rows come from app/services/glossary_terms.json through `python -m app.services.seed_glossary`,
# which makes the table mirror the file. The table holds no user data, so it has none of the
# write-fence triggers that the tables holding a user's history have.

from sqlalchemy import Index, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import APP_SCHEMA, Base

# The longest term the table accepts; the longest of today's terms has 25 characters.
MAX_TERM_LENGTH = 80


# One glossary term with its short plain-language definition.
# Input: an entry of glossary_terms.json, validated by schemas.glossary.GlossaryEntry
# Output: a row in app.glossary_terms
# Used in: services/seed_glossary.py (writes), routers/glossary.py (reads)
class GlossaryTerm(Base):
    __tablename__ = "glossary_terms"
    __table_args__ = {"schema": APP_SCHEMA}

    term: Mapped[str] = mapped_column(String(MAX_TERM_LENGTH), primary_key=True)
    definition: Mapped[str] = mapped_column(Text, nullable=False)
    # the other terms a reader may want next, by their exact `term`
    see_also: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default="[]",
    )


# A term is unique ignoring case: "Lease" and "lease" cannot both be stored.
Index(
    "uq_glossary_terms_term_lower",
    func.lower(GlossaryTerm.term),
    unique=True,
)
