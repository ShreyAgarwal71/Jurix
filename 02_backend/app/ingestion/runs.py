"""Helpers shared by the ingestion commands and the refresh for their rows in law.corpus_runs.

Two kinds of value are built here: a failed run's error (describe_error), and a run's
"current through" label (T-131), the sentence fragment pages show as "Current through <label>":
    release point 119-138 (November 3, 2026)            the U.S. Code
    the 2026 edition, downloaded November 12, 2026       the Indiana Code
    October 14, 2026, the newest opinion's date          case law
"""

from datetime import date

# law.corpus_runs.error holds a short reason, not a traceback: enough to say on a status page
# why a run failed, short enough that a long error message cannot fill the table.
MAX_ERROR_CHARS = 500

# Written out here rather than taken from strftime("%B"), whose month names follow the
# machine's locale: a label must read the same on every machine.
MONTH_NAMES = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)

# The site a statute run's source_name starts with: "uscode.house.gov 119-138", "iga.in.gov 2026"
# (USCODE_SOURCE_NAME and INDIANA_SOURCE_NAME in app/ingestion/statutes/ingest.py).
USCODE_SITE = "uscode.house.gov"
INDIANA_SITE = "iga.in.gov"


def describe_error(error: BaseException) -> str:
    """'<class name>: <message>', cut to MAX_ERROR_CHARS, for a failed run's error column.

    The class name stays because some messages mean little alone: a KeyboardInterrupt has none,
    and an OSError's message does not say that the network failed.
    """
    message = str(error)
    described = f"{type(error).__name__}: {message}" if message else type(error).__name__
    return described[:MAX_ERROR_CHARS]


def written_date(day: date) -> str:
    """'November 3, 2026': the month's name, the day without a leading zero, the year."""
    return f"{MONTH_NAMES[day.month - 1]} {day.day}, {day.year}"


def uscode_label(name: str, released: date | None = None) -> str:
    """'release point 119-138 (November 3, 2026)', or 'release point 119-138' without a date.

    `name` is the release point's name; `released` the date the download page gives for it.
    """
    label = f"release point {name}"
    if released is None:
        return label
    return f"{label} ({written_date(released)})"


def indiana_label(year: int | str, downloaded: date | None = None) -> str:
    """'the 2026 edition, downloaded November 12, 2026', or 'the 2026 edition' without a date.

    The Indiana Code is published once a year, so the edition alone does not say how fresh the
    text is; the day of the download does.
    """
    label = f"the {year} edition"
    if downloaded is None:
        return label
    return f"{label}, downloaded {written_date(downloaded)}"


def case_law_label(newest: date) -> str:
    """'October 14, 2026, the newest opinion's date': case law is as current as its newest
    stored opinion."""
    return f"{written_date(newest)}, the newest opinion's date"


def label_for_source(source_name: str) -> str | None:
    """The undated label of a statute run, read from its source_name; None for any other name.

    "uscode.house.gov 119-102not101" gives "release point 119-102not101", "iga.in.gov 2026"
    gives "the 2026 edition", and a name without a release, such as "uscode.house.gov", gives
    None. These are the rules migration 0022 used to label the runs made before labels existed,
    word for word: the second space-separated part of the name, when it is not empty.
    """
    parts = source_name.split(" ")
    release = parts[1] if len(parts) > 1 else ""
    if not release:
        return None
    if parts[0] == USCODE_SITE:
        return uscode_label(release)
    if parts[0] == INDIANA_SITE:
        return indiana_label(release)
    return None
