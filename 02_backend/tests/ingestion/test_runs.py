"""Specification of the "current through" labels in app/ingestion/runs.py (T-131).

A label is the sentence fragment pages show as "Current through <label>". Its exact words are
the plan's, so these tests compare whole strings. No database is needed.
"""

from datetime import date

import pytest

from app.ingestion.runs import (
    case_law_label,
    indiana_label,
    label_for_source,
    uscode_label,
    written_date,
)


@pytest.mark.parametrize(
    ("day", "written"),
    [
        pytest.param(date(2026, 11, 3), "November 3, 2026", id="no-leading-zero"),
        pytest.param(date(2026, 10, 14), "October 14, 2026", id="two-digit-day"),
        pytest.param(date(2027, 1, 1), "January 1, 2027", id="first-month"),
    ],
)
def test_dates_are_written_with_the_month_name_and_no_leading_zero(day, written):
    assert written_date(day) == written


def test_uscode_label_names_the_release_point_and_its_date_when_known():
    assert uscode_label("119-138", date(2026, 11, 3)) == "release point 119-138 (November 3, 2026)"
    assert uscode_label("119-138") == "release point 119-138"


def test_indiana_label_names_the_edition_and_the_day_of_the_download_when_known():
    assert (
        indiana_label(2026, date(2026, 11, 12)) == "the 2026 edition, downloaded November 12, 2026"
    )
    assert indiana_label(2026) == "the 2026 edition"


def test_case_law_label_names_the_newest_opinions_date():
    assert case_law_label(date(2026, 10, 14)) == "October 14, 2026, the newest opinion's date"


@pytest.mark.parametrize(
    ("source_name", "label"),
    [
        pytest.param("uscode.house.gov 119-102not101", "release point 119-102not101", id="uscode"),
        pytest.param("iga.in.gov 2026", "the 2026 edition", id="indiana"),
        pytest.param("uscode.house.gov", None, id="no-release-point"),
        pytest.param("courtlistener", None, id="case-law"),
    ],
)
def test_label_for_source_follows_the_migrations_rules(source_name, label):
    # Migration 0022 labels the runs made before labels existed by the same two rules.
    assert label_for_source(source_name) == label
