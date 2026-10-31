"""Preview or explicitly backfill documents missing clauses in the configured database."""

import argparse

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.db import SessionLocal
from app.models.clause import Clause
from app.models.documents import Document
from app.services.documents import backfill_document_clauses


def run_backfill(
    db: Session,
    *,
    apply: bool = False,
    batch_size: int = 100,
    document_ids: list[str] | None = None,
) -> dict[str, int]:
    """Scan in bounded ID batches; commit each document atomically through the helper."""
    if not 1 <= batch_size <= 1000:
        raise ValueError("Batch size must be between 1 and 1000.")
    missing = ~select(Clause.id).where(Clause.document_id == Document.id).exists()
    if document_ids is not None:
        missing = missing & Document.id.in_(document_ids)
    candidates = db.scalar(select(func.count()).select_from(Document).where(missing)) or 0
    counts = {
        "candidates": candidates,
        "processed": 0,
        "created_clauses": 0,
        "skipped": 0,
        "failed": 0,
    }
    if not apply:
        return counts

    last_id = ""
    while True:
        ids = list(
            db.scalars(
                select(Document.id)
                .where(missing, Document.id > last_id)
                .order_by(Document.id)
                .limit(batch_size)
            ).all()
        )
        if not ids:
            break
        for document_id in ids:
            try:
                created = backfill_document_clauses(db, document_id)
            except (HTTPException, SQLAlchemyError):
                db.rollback()
                counts["failed"] += 1
            else:
                counts["created_clauses"] += created
                counts["skipped"] += int(created == 0)
            counts["processed"] += 1
        last_id = ids[-1]
    return counts


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true", help="Write missing clauses.")
    mode.add_argument("--dry-run", action="store_true", help="Preview only (the default).")
    parser.add_argument("--batch-size", type=int, default=100)
    parser.add_argument(
        "--document-id", action="append", help="Restrict to this document ID; repeatable."
    )
    args = parser.parse_args()
    if not 1 <= args.batch_size <= 1000:
        parser.error("--batch-size must be between 1 and 1000")
    try:
        with SessionLocal() as db:
            counts = run_backfill(
                db, apply=args.apply, batch_size=args.batch_size, document_ids=args.document_id
            )
    except SQLAlchemyError:
        print("Backfill could not access the database. Check connectivity and migrations.")
        return 1
    print("Mode: " + ("apply" if args.apply else "preview; no changes made"))
    for label, value in counts.items():
        print(f"{label}: {value}")
    return int(counts["failed"] > 0)


if __name__ == "__main__":
    raise SystemExit(main())
