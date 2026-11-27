"""Specification of GET /admin/evaluation and GET /admin/evaluation/{run_id}
(app/routers/evaluation.py; US-07-H, T-90; 03_documents/05 API Contract.md, sections 7 and 18):
the stored runs newest first with their freshness, one run's detail with its comparison against
the previous run and its stored report, and the errors of section 7.

The access rules (401 without a sign-in, 403 for a user who is not an admin, both before any
database session) are tested for every /admin route by tests/test_statute_status.py; the first
test here makes sure both routes are among them.

Tests named test_db_* need the Docker database running and migrated. Each one runs inside a
transaction that is rolled back at the end, and the routes read through the same session. The
runs they store are dated 2100, so they sort above every real run of the dev database, and carry
a suite_version of their own. Git is replaced: the API's commit (evaluation.CURRENT) is made up,
and so are the answers of git_info.ancestry.
"""

from collections.abc import Iterator
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.core.config import REPO_ROOT
from app.core.db import engine, get_db
from app.core.errors import ERROR_MESSAGES
from app.eval import git_info
from app.eval.git_info import GitState
from app.main import app
from app.models import EvaluationRun, User
from app.routers import evaluation
from tests.test_statute_status import ADMIN_PATHS

PATH = "/admin/evaluation"
API_COMMIT = "a" * 40  # the commit the API runs in these tests
OLDER_COMMIT = "b" * 40  # in its history, three commits before it
OTHER_COMMIT = "c" * 40  # not in its history
CASE_TREATMENT_NOTICE = (
    "Jurix does not verify whether a cited case has been overruled or superseded."
)

# One case of each kind, in the shapes app/eval/run.py stores.
RETRIEVAL_CASE = {
    "id": "deposit",
    "question": "My landlord kept my security deposit.",
    "jurisdiction": "US-IN",
    "expected": ["Ind. Code § 32-31-3-12"],
    "related": [],
    "found_rank": 1,
    "found_citation": "Ind. Code § 32-31-3-12",
    "passed": True,
    "top_citations": ["Ind. Code § 32-31-3-12"],
}
ANSWER_CASE = {
    "case_id": "deposit",
    "label": "Security deposit not returned (Indiana)",
    "status": "passed",
    "error": None,
    "answer": {
        "status": "answered",
        "sentences": [
            {
                "sentence_id": "sent_1",
                "text": "A landlord must return the deposit.",
                "citations": [
                    {
                        "citation_number": 1,
                        "source_id": "1637",
                        "validated": True,
                        "support_check": "passed",
                        "independent_check": "passed",
                        "citation": "Ind. Code § 32-31-3-12",
                        "title": "Return of deposits; deductions; liability",
                    }
                ],
            }
        ],
        "word_count": 6,
        "validation_version": "two_check_v1",
        "validation_report": {
            "candidate_sentence_count": 1,
            "kept_sentence_count": 1,
            "removed_sentence_count": 0,
            "removed_citation_count": 0,
            "removed_sentences": [],
            "removed_citations": [],
        },
        "advice_check": "not_flagged",
        "message": None,
    },
    "word_count": 6,
    "every_sentence_cited": True,
    "within_200_words": True,
    "advice_check": "not_flagged",
    "readability": {"formula": "Flesch-Kincaid", "grade": 6.4, "status": "below_target"},
    "answer_text": "A landlord must return the deposit.",
    "simple": None,  # T-140's Simple result; null for a run stored before it
}
CONTRACT_CASE = {
    "case_id": "lease",
    "label": "Synthetic lease",
    "status": "passed",
    "error": None,
    "total_clauses": 1,
    "explained_clauses": 1,
    "within_60_words": 1,
    "advice_not_flagged": 1,
    "clauses": [
        {
            "position": 1,
            "text": "1. Rent is due on the first day of each month.",
            "explanation": "The tenant must pay rent on the first day of each month.",
            "word_count": 12,
            "advice_check": "not_flagged",
        }
    ],
}


@pytest.fixture
def session() -> Iterator[Session]:
    """A session inside a transaction that is rolled back, so the dev database is untouched."""
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()


@pytest.fixture
def admin_client(session: Session) -> Iterator[TestClient]:
    """A client signed in as an admin, whose requests read through `session`. get_current_user
    is replaced, so no token or user row is needed; require_admin still runs."""
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_current_user] = lambda: User(
        clerk_user_id="test-evaluation-admin", email="evaluation-admin@example.test", role="admin"
    )
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)


@pytest.fixture(autouse=True)
def made_up_git(monkeypatch: pytest.MonkeyPatch) -> None:
    """The API runs API_COMMIT with a clean tree; of the other commits, OLDER_COMMIT is three
    commits behind it and any other is of a different history."""
    monkeypatch.setattr(evaluation, "CURRENT", GitState(API_COMMIT, False))

    def ancestry(repo_root, old, new):
        return ("behind", 3) if old == OLDER_COMMIT else ("different_history", None)

    monkeypatch.setattr(git_info, "ancestry", ancestry)


def new_suite() -> str:
    """A suite_version no other test and no real run uses."""
    return f"test-{uuid4().hex[:12]}"


def scores(retrieval_passed: int) -> dict:
    """A completed run's summary: these retrieval passes, full marks elsewhere."""
    return {
        "retrieval": {
            "passed": retrieval_passed,
            "total": 10,
            "required": 8,
            "top_n": 5,
            "result": "pass" if retrieval_passed >= 8 else "fail",
        },
        "answers": {
            "total": 8,
            "all_sentences_cited": 8,
            "within_200_words": 8,
            "advice_not_flagged": 8,
            "readability_formula": "Flesch-Kincaid",
            "average_grade": 15.5,
            "readability_measured_cases": 8,
            "readability_target": {"min": 8, "max": 10},
            "readability_status": "above_target",
            "simple": None,  # T-140's Simple scores; null for a run stored before it
        },
        "contracts": {"passed": 2, "total": 2},
    }


def add_run(
    session: Session,
    minute: int,
    suite: str,
    retrieval_passed: int = 9,
    commit: str | None = API_COMMIT,
    dirty: bool = False,
    status: str = "completed",
    run_id: str | None = None,
) -> EvaluationRun:
    """Store a run made at 00:`minute` on 2100-01-01 UTC: completed with these scores and the
    cases above, or running (no scores yet), or failed (a safe error)."""
    completed = status == "completed"
    run = EvaluationRun(
        id=run_id or f"eval_{uuid4().hex}",
        status=status,
        created_at=datetime(2100, 1, 1, 0, minute, tzinfo=UTC),
        completed_at=None
        if status == "running"
        else datetime(2100, 1, 1, 0, minute, 30, tzinfo=UTC),
        git_commit=commit,
        working_tree_dirty=dirty,
        suite_version=suite,
        summary=scores(retrieval_passed) if completed else None,
        detail=(
            {
                "retrieval_cases": [RETRIEVAL_CASE],
                "answer_cases": [ANSWER_CASE],
                "contract_cases": [CONTRACT_CASE],
            }
            if completed
            else None
        ),
        error=(
            {
                "code": "internal_error",
                "message": ERROR_MESSAGES["internal_error"],
                "retryable": False,
                "details": [],
            }
            if status == "failed"
            else None
        ),
        report_markdown=f"# Evaluation\n\nRetrieval: {retrieval_passed} of 10\n"
        if completed
        else None,
    )
    session.add(run)
    session.flush()
    return run


def test_both_routes_are_admin_routes_so_the_access_tests_cover_them():
    assert {PATH, f"{PATH}/{{run_id}}"} <= set(ADMIN_PATHS)


def test_db_the_list_shows_the_runs_newest_first_with_the_freshness_of_each(admin_client, session):
    suite = new_suite()
    runs = [
        add_run(session, 0, suite, commit=None),
        add_run(session, 1, suite, commit=OTHER_COMMIT),
        add_run(session, 2, suite, commit=OLDER_COMMIT),
        add_run(session, 3, suite, dirty=True),
        add_run(session, 4, suite, status="running"),
    ]

    response = admin_client.get(PATH, params={"limit": 5})

    assert response.status_code == 200
    body = response.json()
    assert list(body) == ["runs", "next_cursor", "current_commit", "disclaimer"]
    assert body["current_commit"] == API_COMMIT
    assert body["disclaimer"] == "Research, not legal advice."
    assert [run["run_id"] for run in body["runs"]] == [run.id for run in reversed(runs)]
    assert [run["freshness"] for run in body["runs"]] == [
        {"status": "up_to_date", "commits_behind": 0},
        {"status": "dirty", "commits_behind": None},
        {"status": "behind", "commits_behind": 3},
        {"status": "different_history", "commits_behind": None},
        {"status": "unknown", "commits_behind": None},
    ]
    running = body["runs"][0]
    assert running["status"] == "running"
    assert running["completed_at"] is None
    assert (running["retrieval"], running["answers"], running["contracts"]) == (None, None, None)
    assert body["runs"][2] == {
        "run_id": runs[2].id,
        "status": "completed",
        "created_at": "2100-01-01T00:02:00Z",
        "completed_at": "2100-01-01T00:02:30Z",
        "git_commit": OLDER_COMMIT,
        "working_tree_dirty": False,
        "suite_version": suite,
        **scores(9),
        "freshness": {"status": "behind", "commits_behind": 3},
    }


def test_db_the_detail_compares_the_newest_run_with_the_one_before_it(admin_client, session):
    suite = new_suite()
    older = add_run(session, 0, suite, retrieval_passed=9)
    newest = add_run(session, 1, suite, retrieval_passed=8)

    response = admin_client.get(f"{PATH}/{newest.id}")

    assert response.status_code == 200
    body = response.json()
    assert list(body) == [
        "run",
        "retrieval_cases",
        "answer_cases",
        "contract_cases",
        "comparison",
        "comparison_reason",
        "report_markdown",
        "case_treatment_notice",
        "error",
        "disclaimer",
    ]
    assert body["run"]["run_id"] == newest.id
    assert body["retrieval_cases"] == [RETRIEVAL_CASE]
    assert body["answer_cases"] == [ANSWER_CASE]
    assert body["contract_cases"] == [CONTRACT_CASE]
    assert body["report_markdown"] == "# Evaluation\n\nRetrieval: 8 of 10\n"
    assert body["case_treatment_notice"] == CASE_TREATMENT_NOTICE
    assert body["error"] is None
    assert body["disclaimer"] == "Research, not legal advice."
    assert body["comparison_reason"] is None
    comparison = body["comparison"]
    assert comparison["previous_run_id"] == older.id
    metrics = {metric["name"]: metric for metric in comparison["metrics"]}
    assert metrics.pop("retrieval_passed") == {
        "name": "retrieval_passed",
        "previous": 9,
        "current": 8,
        "direction": "dropped",
        "regression": True,
    }
    assert list(metrics) == [
        "all_sentences_cited",
        "within_200_words",
        "advice_not_flagged",
        "contracts_passed",
        "average_readability",
    ]
    assert all(metric["direction"] == "unchanged" for metric in metrics.values())
    assert not any(metric["regression"] for metric in metrics.values())


def test_db_a_run_stored_before_t140_reads_its_simple_fields_as_null(admin_client, session):
    run = add_run(session, 0, new_suite())
    # As a run stored before T-140 has them: without the "simple" keys at all.
    run.summary = {
        **run.summary,
        "answers": {key: value for key, value in run.summary["answers"].items() if key != "simple"},
    }
    run.detail = {
        **run.detail,
        "answer_cases": [{key: value for key, value in ANSWER_CASE.items() if key != "simple"}],
    }
    session.flush()

    body = admin_client.get(f"{PATH}/{run.id}").json()

    assert body["run"]["answers"]["simple"] is None
    assert body["answer_cases"][0]["simple"] is None
    assert body["answer_cases"] == [ANSWER_CASE]


def test_db_a_run_after_one_of_another_suite_is_not_compared(admin_client, session):
    suite = new_suite()
    add_run(session, 0, suite)
    add_run(session, 1, suite)
    newest = add_run(session, 2, new_suite())

    body = admin_client.get(f"{PATH}/{newest.id}").json()

    assert body["comparison"] is None
    assert body["comparison_reason"] == "suite_changed"


def test_db_a_failed_run_shows_its_error_and_no_scores_to_compare(admin_client, session):
    suite = new_suite()
    add_run(session, 0, suite)
    failed = add_run(session, 1, suite, status="failed")

    body = admin_client.get(f"{PATH}/{failed.id}").json()

    assert body["run"]["status"] == "failed"
    assert body["error"] == {
        "code": "internal_error",
        "message": ERROR_MESSAGES["internal_error"],
        "retryable": False,
        "details": [],
    }
    assert (body["retrieval_cases"], body["answer_cases"], body["contract_cases"]) == ([], [], [])
    assert body["report_markdown"] is None
    assert {metric["direction"] for metric in body["comparison"]["metrics"]} == {"unavailable"}


def test_db_no_response_holds_a_filesystem_path(admin_client, session):
    run = add_run(session, 0, new_suite())

    for response in (admin_client.get(PATH), admin_client.get(f"{PATH}/{run.id}")):
        assert response.status_code == 200
        assert str(REPO_ROOT) not in response.text
        assert "evaluations/" not in response.text  # the folder the reports are written to


def test_db_an_unknown_run_is_404_evaluation_not_found(admin_client):
    response = admin_client.get(f"{PATH}/eval_no_such_run")

    assert response.status_code == 404
    assert response.json()["error"] == {
        "code": "evaluation_not_found",
        "message": "Evaluation run not found. Return to the evaluation list.",
        "retryable": False,
        "details": [],
    }


@pytest.mark.parametrize("cursor", ["eval_no_such_run", "x" * 300])
def test_db_a_cursor_that_names_no_run_is_422_invalid_cursor(admin_client, cursor):
    response = admin_client.get(PATH, params={"cursor": cursor})

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "invalid_cursor"
    assert error["message"] == "The list position is invalid. Refresh the list."


def test_db_the_cursor_pages_through_the_runs_ties_ordered_by_id(admin_client, session):
    suite = new_suite()
    newest = add_run(session, 1, suite)
    # Two runs of the same moment: the list orders them by id.
    first_id, second_id = sorted(f"eval_{uuid4().hex}" for _ in range(2))
    tied_first = add_run(session, 0, suite, run_id=first_id)
    tied_second = add_run(session, 0, suite, run_id=second_id)

    first = admin_client.get(PATH, params={"limit": 1}).json()
    second = admin_client.get(PATH, params={"limit": 1, "cursor": first["next_cursor"]}).json()
    third = admin_client.get(PATH, params={"limit": 1, "cursor": second["next_cursor"]}).json()

    # While more runs follow, the cursor is the id of the page's last run.
    assert [run["run_id"] for run in first["runs"]] == [newest.id]
    assert first["next_cursor"] == newest.id
    assert [run["run_id"] for run in second["runs"]] == [tied_first.id]
    assert second["next_cursor"] == tied_first.id
    assert [run["run_id"] for run in third["runs"]] == [tied_second.id]
