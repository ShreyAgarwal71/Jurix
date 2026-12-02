"""T-143: a recoverable local transaction around Clerk's idempotent deletion.

The existing upload path retains extracted text/geometry in PostgreSQL, NOT files.
Consequently relational rollback also restores all retained document content. Do not
add a file store without implementing durable quarantine here before enabling it.
"""

import argparse
import logging
from collections.abc import Iterator
from contextlib import contextmanager

import httpx
from fastapi import HTTPException
from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import SessionLocal, engine
from app.core.errors import ERROR_MESSAGES
from app.models.account_deletion import AccountDeletion
from app.models.answer import Answer
from app.models.clause_question import ClauseQuestion
from app.models.documents import Document
from app.models.feedback import Feedback
from app.models.matter import Matter
from app.models.matter_note import MatterNote
from app.models.operation import Operation
from app.models.problem_report import ProblemReport
from app.models.research_query import ResearchQuery
from app.models.retrieval import Retrieval
from app.models.terms import TermsAcceptance
from app.models.user import User
from app.services.account_access import LOCK_SEED, require_active_account

log = logging.getLogger(__name__)
DISCLAIMER = "Research, not legal advice."
SUCCESS = "Your account and its data were deleted"
FAILED = ERROR_MESSAGES["account_deletion_failed"]
PENDING = ERROR_MESSAGES["account_deletion_pending"]


class ProviderRejected(Exception):
    """Clerk explicitly refused this deletion without deleting the identity."""


class ProviderUnknown(Exception):
    """A timeout, network failure, or server error cannot establish the outcome."""


class ClerkDeletion:
    def __init__(self) -> None:
        # The key comes from the app's settings, which read the repo's .env (app/core/config.py):
        # the API is not started with the key exported, so the process environment lacks it.
        self.key = settings.clerk_secret_key.get_secret_value()
        if not self.key:
            raise ProviderRejected()

    def delete(self, subject: str) -> None:
        # A Clerk id is a single path segment. Never put untrusted URLs in this call.
        from urllib.parse import quote

        try:
            response = httpx.delete(
                "https://api.clerk.com/v1/users/" + quote(subject, safe=""),
                headers={"Authorization": "Bearer " + self.key},
                timeout=10,
                follow_redirects=False,
            )
        except httpx.RequestError:
            raise ProviderUnknown() from None
        if response.status_code in (200, 204, 404):
            return  # A prior successful delete followed by a retry is safe.
        if response.status_code in (400, 401, 403, 422, 429):
            raise ProviderRejected()
        raise ProviderUnknown()  # Includes redirects; never leak authorization to another host.


def preview(db: Session, subject: str) -> dict:
    require_active_account(db, subject)
    user_ids = select(User.id).where(User.clerk_user_id == subject)
    matter_ids = select(Matter.id).where(Matter.user_id.in_(user_ids))

    def count(model, predicate) -> int:
        return db.scalar(select(func.count()).select_from(model).where(predicate)) or 0

    return {
        "counts": {
            "matters": count(Matter, Matter.user_id.in_(user_ids)),
            "notes": count(MatterNote, MatterNote.matter_id.in_(matter_ids)),
            "documents": count(Document, Document.user_id == subject),
            "research_requests": count(ResearchQuery, ResearchQuery.user_id == subject),
            "answers": count(Answer, Answer.user_id == subject)
            + count(
                ClauseQuestion,
                (ClauseQuestion.user_id == subject) & (ClauseQuestion.status == "answered"),
            ),
        },
        "account": True,
        "disclaimer": DISCLAIMER,
    }


def remove_local_rows(db: Session, subject: str) -> None:
    """Delete roots in FK order; PostgreSQL cascades private document/matter children.

    Facts, law snapshots, and extraction layouts are JSON within their owning rows.
    Ratings/problem reports and original-file storage do not exist in this revision;
    their future tasks must extend this cleanup and the migration's fencing triggers.
    """
    db.execute(
        text("SELECT set_config('jurix.deleting_subject', :subject, true)"), {"subject": subject}
    )
    user_ids = select(User.id).where(User.clerk_user_id == subject)
    # Matters hold polymorphic answer/document items, so remove them before targets.
    db.execute(delete(Matter).where(Matter.user_id.in_(user_ids)))
    db.execute(delete(ProblemReport).where(ProblemReport.user_id == subject))
    db.execute(delete(Feedback).where(Feedback.user_id == subject))
    db.execute(delete(ClauseQuestion).where(ClauseQuestion.user_id == subject))
    db.execute(delete(Document).where(Document.user_id == subject))
    db.execute(delete(Answer).where(Answer.user_id == subject))
    db.execute(delete(Retrieval).where(Retrieval.user_id == subject))
    db.execute(delete(ResearchQuery).where(ResearchQuery.user_id == subject))
    db.execute(delete(Operation).where(Operation.user_id == subject))
    db.execute(delete(TermsAcceptance).where(TermsAcceptance.user_id.in_(user_ids)))
    db.execute(delete(User).where(User.clerk_user_id == subject))
    db.flush()


@contextmanager
def deletion_session(subject: str) -> Iterator[Session]:
    """Serialize retries across processes, retaining the lock across journal commits.

    Root/child write triggers take the matching shared transaction lock. Once the
    prepared intent commits, new jobs/writes are fenced. Existing writes finish
    before cleanup; a worker returning later cannot save or resurrect private data.
    """
    with engine.connect() as connection:
        connection.execute(
            text("SELECT pg_advisory_lock(hashtextextended(:subject, :seed))"),
            {"subject": subject, "seed": LOCK_SEED},
        )
        connection.commit()
        try:
            with Session(bind=connection, expire_on_commit=False) as db:
                yield db
        finally:
            # Session.close rolled back any open local transaction before unlocking.
            connection.rollback()
            connection.execute(
                text("SELECT pg_advisory_unlock(hashtextextended(:subject, :seed))"),
                {"subject": subject, "seed": LOCK_SEED},
            )
            connection.commit()


def delete_account(subject: str) -> dict:
    with deletion_session(subject) as db:
        intent = db.get(AccountDeletion, subject)
        if intent is not None and intent.status == "completed":
            return {"deleted": True, "message": SUCCESS, "disclaimer": DISCLAIMER}
        resuming = intent is not None and intent.status == "provider_pending"
        try:
            provider = ClerkDeletion()  # Missing configuration never starts cleanup.
        except ProviderRejected:
            if intent is not None and intent.status == "prepared":
                db.delete(intent)
                db.commit()  # A prepared-only attempt never contacted Clerk.
            raise HTTPException(
                503, detail="account_deletion_pending" if resuming else "account_deletion_failed"
            ) from None
        if intent is None:
            intent = AccountDeletion(clerk_user_id=subject, status="prepared")
            db.add(intent)
            db.commit()  # Durable fence, no local/private row has been removed.

        attempted = False
        try:
            # Validate cleanup before recording a possible external call. If this
            # fails there is provably no Clerk side effect and all rows roll back.
            remove_local_rows(db, subject)
            db.rollback()
            intent = db.get(AccountDeletion, subject)
            intent.status = "provider_pending"
            db.commit()  # Crash from now on requires reconciliation, never a false rollback claim.
            remove_local_rows(db, subject)
            attempted = True
            provider.delete(subject)  # Final external step, before the local commit.
            intent.status = "completed"
            db.commit()
        except Exception as error:  # noqa: BLE001 -- all failures need durable outcome classification
            db.rollback()
            known_unchanged = not resuming and (
                not attempted or isinstance(error, ProviderRejected)
            )
            if known_unchanged:
                db.execute(delete(AccountDeletion).where(AccountDeletion.clerk_user_id == subject))
                db.commit()  # Restore normal access only when no external deletion occurred.
                raise HTTPException(503, detail="account_deletion_failed") from None
            # The committed provider_pending journal remains even when the final
            # local commit failed. A retry repeats idempotent cleanup + Clerk DELETE.
            log.warning("Account deletion awaits reconciliation; no exception payload logged")
            raise HTTPException(503, detail="account_deletion_pending") from None
        return {"deleted": True, "message": SUCCESS, "disclaimer": DISCLAIMER}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Reconcile account deletion after session revocation"
    )
    parser.add_argument("--list-pending", action="store_true")
    parser.add_argument("--clerk-user-id")
    args = parser.parse_args()
    if args.list_pending:
        with SessionLocal() as db:
            for subject, status in db.execute(
                select(AccountDeletion.clerk_user_id, AccountDeletion.status).where(
                    AccountDeletion.status != "completed"
                )
            ):
                print(subject, status)  # Operator-only identity metadata, never tokens/content.
    elif args.clerk_user_id:
        try:
            delete_account(args.clerk_user_id)
        except HTTPException as error:
            print(error.detail)
            raise SystemExit(1) from None
        print("Account deletion completed.")
    else:
        parser.error("Choose --list-pending or --clerk-user-id ID")


if __name__ == "__main__":
    main()
