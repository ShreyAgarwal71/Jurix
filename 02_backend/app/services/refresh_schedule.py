"""When the corpus is refreshed next, and when it last was, for the two status pages (T-132).

The monthly refresh is a crontab entry that runs 02_backend/refresh_monthly.sh on the first day
of each month at 08:00 UTC (the README's "Refresh the corpus" section). Nothing in the database
holds that schedule, so the next date is computed here from the same two numbers.

This is a service module, not an ingestion one: app/models/corpus_run.py keeps the services from
importing the ingestion code, so the status values come from the model file.
"""

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import CorpusRun
from app.models.corpus_run import SUCCEEDED

REFRESH_DAY = 1  # the scheduled entry runs on the first day of each month
REFRESH_HOUR_UTC = 8  # at 08:00 UTC, 03:00 in Indiana in winter; the README's crontab line agrees


def next_scheduled_refresh(now: datetime) -> datetime:
    """The next moment the scheduled entry runs: the first day of a month at REFRESH_HOUR_UTC.

    The entry runs on its day whatever happened before, so a failed or missed run does not move
    the date, and the date is never in the past. `now` must carry its time zone: a naive time
    would be read as this machine's local time without a word.
    """
    if now.tzinfo is None:
        raise ValueError("now must carry a time zone")
    now = now.astimezone(UTC)
    run = now.replace(day=REFRESH_DAY, hour=REFRESH_HOUR_UTC, minute=0, second=0, microsecond=0)
    if run > now:
        return run
    if run.month == 12:
        return run.replace(year=run.year + 1, month=1)
    return run.replace(month=run.month + 1)


def last_successful_refresh(db: Session, corpus_type: str) -> datetime | None:
    """When the newest succeeded refresh of one corpus ("statute" or "case_law") finished.

    A refresh run is one that counted its sections: the ingestion commands leave
    sections_added empty, and a first load of the corpus is not a refresh.
    """
    return db.scalar(
        select(func.max(CorpusRun.finished_at)).where(
            CorpusRun.corpus_type == corpus_type,
            CorpusRun.status == SUCCEEDED,
            CorpusRun.sections_added.is_not(None),
        )
    )
