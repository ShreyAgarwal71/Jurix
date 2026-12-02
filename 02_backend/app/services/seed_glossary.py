"""Seed the glossary from glossary_terms.json, so that app.glossary_terms mirrors the file (T-137).

Run `python -m app.services.seed_glossary` after `alembic upgrade head` on every database, and
again after the file is edited.
"""

import json
from pathlib import Path

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.db import SessionLocal
from app.models.glossary_term import GlossaryTerm
from app.schemas.glossary import GlossaryEntry

# The terms live in a JSON file beside this module, so they are easy to read and edit.
TERMS_FILE = Path(__file__).with_name("glossary_terms.json")


def load_terms(path: Path = TERMS_FILE) -> list[GlossaryEntry]:
    """Read and check the file's entries.

    Each entry is validated by GlossaryEntry (a definition of 1 to 40 words, no unknown keys).
    Raises ValueError naming the term when two terms are equal ignoring case, or when a
    `see_also` names a term the file does not have.
    """
    raw_entries = json.loads(path.read_text(encoding="utf-8"))
    entries = [GlossaryEntry.model_validate(raw) for raw in raw_entries]
    check_unique_terms(entries)
    check_see_also(entries)
    return entries


def check_unique_terms(entries: list[GlossaryEntry]) -> None:
    """Refuse two terms that differ only in case (the table's lower(term) index would too)."""
    seen: set[str] = set()
    for entry in entries:
        key = entry.term.lower()
        if key in seen:
            raise ValueError(f"glossary term listed twice, ignoring case: {entry.term}")
        seen.add(key)


def check_see_also(entries: list[GlossaryEntry]) -> None:
    """Refuse a `see_also` that points to a term the file does not have."""
    terms = {entry.term for entry in entries}
    for entry in entries:
        for other in entry.see_also:
            if other not in terms:
                raise ValueError(f"glossary term {entry.term} has an unknown see_also: {other}")


def seed_glossary(db: Session, entries: list[GlossaryEntry] | None = None) -> int:
    """Make the table hold exactly `entries` (the file's when None); the caller owns the transaction.

    Rows whose term is not among the entries are deleted FIRST, and only then is each entry
    upserted by `term`. The order matters: when a term's capitals change ("Lease" to "lease"),
    the old row must be gone before the new one is inserted, or the two would collide on the
    unique lower(term) index. Returns the number of entries.
    """
    if entries is None:
        entries = load_terms()

    terms = [entry.term for entry in entries]
    db.execute(delete(GlossaryTerm).where(GlossaryTerm.term.not_in(terms)))

    for entry in entries:
        values = entry.model_dump()
        statement = insert(GlossaryTerm).values(**values)
        statement = statement.on_conflict_do_update(
            index_elements=["term"],
            set_={"definition": values["definition"], "see_also": values["see_also"]},
        )
        db.execute(statement)

    return len(entries)


def main() -> None:
    with SessionLocal.begin() as db:
        count = seed_glossary(db)

    print(f"Seeded {count} glossary terms.")


if __name__ == "__main__":
    main()
