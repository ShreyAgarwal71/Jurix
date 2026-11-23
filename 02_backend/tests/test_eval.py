"""Specification of the evaluation (US-07-H, T-90 and T-91): the run of app/eval/run.py with its
stored row and Markdown report, the command (app/eval/__main__.py), the readability grade, the
comparison with the previous run, the git helpers and the suite of app/eval/cases.json.

No test needs the corpus, the network or a key. The model is tests/test_generation.py's
FakeAiClient (canned replies and verdicts, every prompt kept), used as both the answer and the
explanation client; the search returns the demo fixture's five passages for any text, and the
benchmark is a canned report of ten questions.

Tests named test_db_* need the Docker database running and migrated (app.evaluation_runs). Each
one runs inside a transaction that is rolled back at the end, so the dev database is left as it
was, and gives its suite a suite_version of its own, so that its row is found among the dev
database's real ones. A case's model error fails only that case, so a fake out of replies would
not fail the test by itself: every run test checks the case statuses and the prompts sent too.
"""

import json
from collections.abc import Callable, Iterator
from contextlib import nullcontext
from datetime import UTC, datetime
from pathlib import Path
from typing import NamedTuple
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

import app.eval.__main__ as command
from app.ai.client import ModelTimeoutError, ModelUnavailableError
from app.ai.purdue_genai import PurdueGenAiClient
from app.core.db import engine
from app.core.errors import ERROR_MESSAGES
from app.eval import git_info
from app.eval.compare import compare
from app.eval.git_info import GitState, ancestry, describe, freshness, run_git
from app.eval.readability import flesch_kincaid_grade, readability_status, syllables
from app.eval.report import render_report
from app.eval.run import run_evaluation
from app.models.evaluation_run import EvaluationRun
from app.schemas.evaluation import AnswerCase, ContractCase, RunSummary
from app.schemas.retrieval_benchmark import BenchmarkReport, BenchmarkResult
from app.services.answers import NO_SUPPORT_MESSAGE
from app.services.generation import (
    SIMPLE,
    SUPPORTED,
    DraftSentence,
    Passage,
    build_prompt,
    word_count,
)
from tests.test_generation import (
    GOOD_DRAFT,
    GOOD_REPLY,
    GOOD_VERDICTS,
    NOTHING_UNSTATED,
    UNSTATED_DEADLINE,
    FakeAiClient,
    load_fixture,
)

SUITE = json.loads(command.CASES_FILE.read_text(encoding="utf-8"))
CONTRACTS_DIR = Path(__file__).parent / "fixtures" / "contracts"
# The commit the runs of these tests are made on (git_info.describe is replaced).
RUN_COMMIT = "0123456789abcdef0123456789abcdef01234567"
# Stands in for a key on the fake model, which the report must never hold. It is not a real key
# and has no key's prefix, so the repository's secret check finds nothing here.
KEY_MARKER = "fake-genai-key-marker"
# The clauses Shrey's splitter finds in the suite's two contracts, the lease's then the terms'.
LEASE_CLAUSES, TERMS_CLAUSES = 34, 40
# One answer case's replies when it keeps GOOD_DRAFT's two sentences: the draft, then the second
# check of each sentence. Its verdicts are GOOD_VERDICTS.
GOOD_ANSWER = [GOOD_REPLY, NOTHING_UNSTATED, NOTHING_UNSTATED]

# The same case in the Simple style (T-140): GOOD_DRAFT's sentences have 30 and 32 words, over
# the Simple cap of 25, so the Simple answer gets a draft of its own. Two sentences of 22 and 18
# words, each citing one passage of the fixture, so each costs its support check (no citation
# question for a lone citation) and its second check. They read at grade 10.2.
SIMPLE_DRAFT = [
    DraftSentence(
        sentence="A landlord must return a security deposit within 45 days after the rental "
        "agreement ends and the tenant gives back the unit.",
        source_ids=["1637"],
    ),
    DraftSentence(
        sentence="A landlord who mails no list of damages within 45 days must return the full "
        "deposit right away.",
        source_ids=["1641"],
    ),
]
SIMPLE_REPLY = json.dumps({"sentences": [sentence.model_dump() for sentence in SIMPLE_DRAFT]})
SIMPLE_ANSWER = [SIMPLE_REPLY, NOTHING_UNSTATED, NOTHING_UNSTATED]
SIMPLE_VERDICTS = [SUPPORTED, SUPPORTED]
SIMPLE_GRADE = 10.2
# A second Simple answer with another grade, for the tests that tell the paired average from
# an average over every graded case: sentences of 18 and 8 words, citing 1640 and 1637, at grade
# 4.9.
OTHER_SIMPLE_DRAFT = [
    DraftSentence(
        sentence="A landlord who keeps part of a deposit must send the tenant a written list of "
        "the damages.",
        source_ids=["1640"],
    ),
    DraftSentence(sentence="The tenant may then get back the rest.", source_ids=["1637"]),
]
OTHER_SIMPLE_ANSWER = [
    json.dumps({"sentences": [sentence.model_dump() for sentence in OTHER_SIMPLE_DRAFT]}),
    NOTHING_UNSTATED,
    NOTHING_UNSTATED,
]
# One case answered in both styles, as the run asks: the Detailed script, then the Simple one.
CASE_ANSWER = GOOD_ANSWER + SIMPLE_ANSWER
CASE_VERDICTS = GOOD_VERDICTS + SIMPLE_VERDICTS
# The model calls of such a case: three for each style (a draft and two second checks).
CASE_PROMPTS = 6

# --- Readability ---------------------------------------------------------------------------------


def test_a_short_plain_sentence_reads_below_the_target():
    assert flesch_kincaid_grade(["The tenant must pay rent each month."]) == 0.6


def test_two_plain_sentences_about_a_deposit_read_within_the_target():
    sentences = [
        (
            "A landlord must return the deposit within forty-five days after the tenant leaves "
            "and gives a mailing address."
        ),
        "The landlord may keep part of it for unpaid rent or damage beyond ordinary wear.",
    ]
    assert flesch_kincaid_grade(sentences) == 9.4


def test_a_legalistic_sentence_reads_far_above_the_target():
    sentence = (
        "Notwithstanding the aforementioned considerations, the lessor's obligations are "
        "enumerated comprehensively."
    )
    assert flesch_kincaid_grade([sentence]) == 29.6


def test_no_sentence_has_no_grade():
    assert flesch_kincaid_grade([]) is None


@pytest.mark.parametrize(
    ("word", "count"),
    [("deposit", 3), ("the", 1), ("made", 1), ("table", 2), ("free", 1), ("rule", 1)],
)
def test_syllables_drop_a_silent_final_e_but_keep_le_and_ee(word, count):
    assert syllables(word) == count


@pytest.mark.parametrize(
    ("grade", "status"),
    [
        (7.9, "below_target"),
        (8, "within_target"),
        (10, "within_target"),
        (10.1, "above_target"),
        (None, "unavailable"),
    ],
)
def test_the_target_is_grade_8_to_10_inclusive(grade, status):
    assert readability_status(grade) == status


# --- The comparison ------------------------------------------------------------------------------

METRIC_NAMES = [
    "retrieval_passed",
    "all_sentences_cited",
    "within_200_words",
    "advice_not_flagged",
    "contracts_passed",
    "average_readability",
]


def run_summary(
    run_id: str, retrieval_passed: int = 9, average_grade: float | None = 9.0, scored: bool = True
) -> RunSummary:
    """A completed run's summary with these scores and full marks elsewhere; with scored=False,
    a failed run's, which has no scores."""
    scores = {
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
            "average_grade": average_grade,
            "readability_measured_cases": 8,
            "readability_target": {"min": 8, "max": 10},
            "readability_status": readability_status(average_grade),
        },
        "contracts": {"passed": 2, "total": 2},
    }
    if not scored:
        scores = {"retrieval": None, "answers": None, "contracts": None}
    return RunSummary.model_validate(
        {
            "run_id": run_id,
            "status": "completed" if scored else "failed",
            "created_at": datetime(2100, 1, 1, tzinfo=UTC),
            "completed_at": datetime(2100, 1, 1, 0, 5, tzinfo=UTC),
            "git_commit": "a" * 40,
            "working_tree_dirty": False,
            "suite_version": "test-suite",
            **scores,
            "freshness": {"status": "up_to_date", "commits_behind": 0},
        }
    )


def test_a_dropped_count_is_a_regression_and_the_rest_stayed_the_same():
    comparison = compare(run_summary("new", retrieval_passed=8), run_summary("old"))

    assert comparison.previous_run_id == "old"
    assert [metric.name for metric in comparison.metrics] == METRIC_NAMES
    metrics = {metric.name: metric.model_dump() for metric in comparison.metrics}
    assert metrics["retrieval_passed"] == {
        "name": "retrieval_passed",
        "previous": 9,
        "current": 8,
        "direction": "dropped",
        "regression": True,
    }
    for name in METRIC_NAMES[1:]:
        assert metrics[name]["direction"] == "unchanged"
        assert metrics[name]["regression"] is False


def test_a_grown_count_improved():
    comparison = compare(run_summary("new", retrieval_passed=10), run_summary("old"))

    assert comparison.metrics[0].direction == "improved"
    assert comparison.metrics[0].regression is False


@pytest.mark.parametrize(
    ("previous", "current", "direction"),
    [
        (11, 9.5, "improved"),  # into the target
        (9, 9.5, "unchanged"),  # both within it
        (10.3, 7.7, "unchanged"),  # both 0.3 away, once rounded
        (9.5, 12, "dropped"),  # out of it
    ],
)
def test_readability_improves_as_it_comes_closer_to_the_target(previous, current, direction):
    comparison = compare(
        run_summary("new", average_grade=current), run_summary("old", average_grade=previous)
    )

    readability = comparison.metrics[-1]
    assert readability.name == "average_readability"
    assert (readability.previous, readability.current) == (previous, current)
    assert readability.direction == direction
    assert readability.regression is (direction == "dropped")


def test_a_run_without_scores_is_unavailable_on_every_metric_and_never_a_regression():
    comparison = compare(run_summary("new", scored=False), run_summary("old"))

    assert {metric.direction for metric in comparison.metrics} == {"unavailable"}
    assert not any(metric.regression for metric in comparison.metrics)
    assert all(metric.current is None for metric in comparison.metrics)


def test_a_missing_grade_is_unavailable():
    comparison = compare(run_summary("new", average_grade=None), run_summary("old"))

    assert comparison.metrics[-1].direction == "unavailable"


def test_there_is_no_comparison_without_a_previous_run():
    assert compare(run_summary("new"), None) is None


# --- Git -----------------------------------------------------------------------------------------


@pytest.fixture
def no_outer_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """`tmp_path`, where git sees no repository but the ones a test makes: git is kept from
    looking above it, and from a repository that a hook running these tests would point it at."""
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    return tmp_path


def git(repo: Path, *args: str) -> str:
    """Run git in `repo` through run_git itself and return what it printed; git must succeed."""
    result = run_git(repo, *args)
    assert result is not None
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def commit_file(repo: Path, name: str, text: str) -> str:
    """Write `name`, commit it, and return the new commit's hash."""
    (repo / name).write_text(text, encoding="utf-8")
    git(repo, "add", name)
    git(repo, "commit", "--quiet", "-m", f"Write {name}")
    return git(repo, "rev-parse", "HEAD")


class Repo(NamedTuple):
    """A test repository and its three commits."""

    path: Path
    first: str
    second: str  # checked out, a child of first
    side: str  # on another branch, also a child of first


@pytest.fixture
def repo(no_outer_git: Path) -> Repo:
    """A repository in tmp_path with two commits on its first branch, and a side commit made from
    the first one on another branch; the first branch is checked out again. All local, no
    network; the identity is set in this repository only, with placeholder values."""
    path = no_outer_git / "repo"
    path.mkdir()
    git(path, "init", "--quiet")
    git(path, "config", "user.name", "Evaluation Test")
    git(path, "config", "user.email", "evaluation-test@example.test")
    git(path, "config", "commit.gpgsign", "false")
    first = commit_file(path, "a.txt", "one\n")
    second = commit_file(path, "a.txt", "two\n")
    git(path, "checkout", "--quiet", "-b", "side", first)
    side = commit_file(path, "b.txt", "side\n")
    git(path, "checkout", "--quiet", "-")
    return Repo(path, first, second, side)


def test_describe_names_the_full_commit_and_a_clean_tree(repo):
    assert describe(repo.path) == GitState(repo.second, False)
    assert len(repo.second) == 40


def test_an_untracked_file_makes_the_tree_dirty(repo):
    (repo.path / "new.txt").write_text("untracked\n", encoding="utf-8")

    assert describe(repo.path) == GitState(repo.second, True)


def test_an_ancestor_is_behind_by_the_commits_since(repo):
    assert ancestry(repo.path, repo.first, repo.second) == ("behind", 1)


def test_a_commit_of_another_branch_is_a_different_history(repo):
    assert ancestry(repo.path, repo.side, repo.second) == ("different_history", None)


def test_a_commit_the_repository_lacks_is_unknown(repo):
    assert ancestry(repo.path, "0" * 40, repo.second) == ("unknown", None)


def test_outside_a_repository_nothing_is_known(no_outer_git):
    empty = no_outer_git / "empty"
    empty.mkdir()

    assert describe(empty) == GitState(None, False)


@pytest.mark.parametrize(
    ("run_commit", "run_dirty", "current", "expected"),
    [
        (None, False, GitState("b" * 40, False), ("unknown", None)),
        ("a" * 40, False, GitState(None, False), ("unknown", None)),
        ("a" * 40, True, GitState("a" * 40, False), ("dirty", None)),  # never "up to date"
        ("a" * 40, False, GitState("a" * 40, True), ("dirty", None)),
        ("a" * 40, False, GitState("a" * 40, False), ("up_to_date", 0)),
        ("c" * 40, False, GitState("b" * 40, False), ("behind", 3)),
    ],
)
def test_freshness_checks_unknown_then_dirty_then_the_same_commit_then_ancestry(
    run_commit, run_dirty, current, expected, monkeypatch
):
    # ancestry is asked only for two different, clean, known commits.
    monkeypatch.setattr(git_info, "ancestry", lambda root, old, new: ("behind", 3))

    result = freshness(run_commit, run_dirty, current, Path("/unused"))

    assert (result.status, result.commits_behind) == expected


# --- The run: fixtures and fakes -----------------------------------------------------------------


@pytest.fixture
def session() -> Iterator[Session]:
    """A session inside a transaction that is rolled back, so the dev database is untouched."""
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()


def fake_search_passages(db: Session, text: str, jurisdiction: str) -> list[Passage]:
    """The demo fixture's five passages, whatever the text, as live retrieval would return them."""
    return [Passage.model_validate(hit) for hit in load_fixture()["retrieval"]["hits"]]


def fake_benchmark(db: Session) -> BenchmarkReport:
    """A benchmark report of ten questions, eight of them found at rank 1, without the corpus."""
    results = [
        BenchmarkResult(
            id=f"q{n}",
            question=f"Benchmark question {n}?",
            jurisdiction="US-IN",
            expected=[f"Ind. Code § 1-1-1-{n}"],
            related=[],
            found_rank=1 if n <= 8 else None,
            found_citation=f"Ind. Code § 1-1-1-{n}" if n <= 8 else None,
            passed=n <= 8,
            top_citations=[f"Ind. Code § 1-1-1-{n}"] if n <= 8 else [],
        )
        for n in range(1, 11)
    ]
    return BenchmarkReport(
        results=results,
        passed_count=8,
        total=10,
        required=8,
        top_n=5,
        passed=True,
        ran_at=datetime.now(UTC),
        seconds=0.5,
    )


def explanation(position: int) -> str:
    """An acceptable explanation of a clause: 20 words, no advice."""
    return (
        f"This clause describes part {position} of the agreement between the two parties in "
        "plain and simple everyday words right here."
    )


def contract_replies() -> list[str]:
    """The model's replies for the suite's two contracts: one per batch of ten clauses, keyed by
    clause position as the prompt asks, every clause explained."""
    replies = []
    for clause_count in (LEASE_CLAUSES, TERMS_CLAUSES):
        for first in range(1, clause_count + 1, 10):
            positions = range(first, min(first + 10, clause_count + 1))
            texts = {str(position): explanation(position) for position in positions}
            replies.append(json.dumps({"explanations": texts}))
    return replies


def model(replies: list, verdicts: list) -> FakeAiClient:
    """The fake model, holding a key the report must never show."""
    fake = FakeAiClient(replies, verdicts)
    fake.api_key = KEY_MARKER
    return fake


def good_model(answer_cases: int = 8) -> FakeAiClient:
    """A model whose every answer case keeps GOOD_DRAFT's two sentences in the Detailed style and
    SIMPLE_DRAFT's two in the Simple style, then explains every clause of both contracts."""
    return model(CASE_ANSWER * answer_cases + contract_replies(), CASE_VERDICTS * answer_cases)


def suite(answer_cases: list[dict] | None = None, contract_cases: list[dict] | None = None) -> dict:
    """The suite of cases.json with a suite_version of its own, or with the cases given."""
    return {
        "suite_version": f"test-{uuid4().hex[:12]}",
        "answer_cases": SUITE["answer_cases"] if answer_cases is None else answer_cases,
        "contract_cases": SUITE["contract_cases"] if contract_cases is None else contract_cases,
    }


@pytest.fixture
def evaluate(
    session: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Callable[..., EvaluationRun]:
    """Runs the evaluation on the test's session, its report going to tmp_path, with the fake
    search and benchmark unless a test passes others. The run is made on RUN_COMMIT, clean."""
    monkeypatch.setattr(git_info, "describe", lambda repo_root: GitState(RUN_COMMIT, False))

    def run(client, cases, search=fake_search_passages, benchmark=fake_benchmark):
        return run_evaluation(
            session,
            answer_client=client,
            explain_client=client,
            cases=cases,
            fixtures_dir=CONTRACTS_DIR,
            out_dir=tmp_path,
            search_passages=search,
            benchmark=benchmark,
        )

    return run


def stored(session: Session, cases: dict) -> EvaluationRun:
    """The one run of the suite `cases`, as the database has it."""
    return session.scalars(
        select(EvaluationRun).where(EvaluationRun.suite_version == cases["suite_version"])
    ).one()


def table_rows(markdown: str, heading: str) -> list[str]:
    """The data rows of the first table under the report's `## heading`."""
    section = markdown.split(f"\n## {heading}\n", 1)[1]
    rows = []
    for line in section.splitlines():
        if line.startswith("| "):
            rows.append(line)
        elif rows:
            break  # the table has ended
    return rows[2:]  # after the header row and its rule


# --- The run -------------------------------------------------------------------------------------


class WatchingModel(FakeAiClient):
    """A FakeAiClient that notes, at its first generate call, whether the session has a
    transaction open, and what the run's row says then."""

    def __init__(self, session: Session, suite_version: str, replies: list, verdicts: list):
        super().__init__(replies, verdicts)
        self.session = session
        self.suite_version = suite_version
        self.at_first_call: tuple[bool, str] | None = None

    def generate(self, prompt: str) -> str:
        if self.at_first_call is None:
            # in_transaction() first: the query after it starts a transaction of its own. A
            # flushed row reads the same through this session, but in_transaction() is True
            # after a flush and False after a commit.
            outside = not self.session.in_transaction()
            status = self.session.scalars(
                select(EvaluationRun.status).where(
                    EvaluationRun.suite_version == self.suite_version
                )
            ).one()
            self.at_first_call = (outside, status)
        return super().generate(prompt)


def test_db_the_run_is_committed_running_before_the_first_model_call_then_completes(
    session, evaluate
):
    cases = suite()
    fake = WatchingModel(
        session, cases["suite_version"], CASE_ANSWER * 8 + contract_replies(), CASE_VERDICTS * 8
    )

    run = evaluate(fake, cases)

    assert fake.at_first_call == (True, "running")
    row = stored(session, cases)
    assert row.id == run.id
    assert row.id.startswith("eval_")
    assert row.status == "completed"
    assert row.completed_at is not None
    assert row.error is None
    assert (row.git_commit, row.working_tree_dirty) == (RUN_COMMIT, False)
    # Eight cases of two answers of three calls each, eight batches.
    assert len(fake.prompts) == 8 * CASE_PROMPTS + 8
    assert fake.verdicts == []


def test_db_a_good_run_scores_every_case_and_stores_its_evidence(session, evaluate):
    fake = good_model()

    run = evaluate(fake, suite())

    assert run.summary["retrieval"] == {
        "passed": 8,
        "total": 10,
        "required": 8,
        "top_n": 5,
        "result": "pass",
    }
    assert run.summary["answers"] == {
        "total": 8,
        "all_sentences_cited": 8,
        "within_200_words": 8,
        "advice_not_flagged": 8,
        "readability_formula": "Flesch-Kincaid",
        "average_grade": 15.5,
        "readability_measured_cases": 8,
        "readability_target": {"min": 8, "max": 10},
        "readability_status": "above_target",
        "simple": {
            "all_sentences_cited": 8,
            "within_word_limit": 8,
            "within_sentence_limit": 8,
            "advice_not_flagged": 8,
            "max_words": 120,
            "max_sentence_words": 25,
            "average_grade": SIMPLE_GRADE,
            "readability_measured_cases": 8,
            "comparison": {
                "paired_cases": 8,
                "detailed_average": 15.5,
                "simple_average": SIMPLE_GRADE,
                "simple_is_lower": True,
            },
        },
    }
    assert run.summary["contracts"] == {"passed": 2, "total": 2}
    assert len(run.detail["retrieval_cases"]) == 10
    answer_cases = run.detail["answer_cases"]
    assert [case["case_id"] for case in answer_cases] == [
        case["case_id"] for case in SUITE["answer_cases"]
    ]
    for case in answer_cases:
        AnswerCase.model_validate(case)  # the shape GET /admin/evaluation/{run_id} returns
        assert case["status"] == "passed"
        assert case["word_count"] == 62
        assert case["answer_text"] == " ".join(sentence.sentence for sentence in GOOD_DRAFT)
        assert case["readability"] == {
            "formula": "Flesch-Kincaid",
            "grade": 15.5,
            "status": "above_target",
        }
        assert case["answer"]["status"] == "answered"
        # The citation numbers of the page: 1637 first, then 1640 and 1641, 1637 again.
        numbers = [
            [citation["citation_number"] for citation in sentence["citations"]]
            for sentence in case["answer"]["sentences"]
        ]
        assert numbers == [[1], [2, 3, 1]]
    contract_cases = run.detail["contract_cases"]
    for case, clause_count in zip(contract_cases, (LEASE_CLAUSES, TERMS_CLAUSES), strict=True):
        ContractCase.model_validate(case)
        assert case["status"] == "passed"
        assert case["error"] is None
        assert (
            case["total_clauses"],
            case["explained_clauses"],
            case["within_60_words"],
            case["advice_not_flagged"],
        ) == (clause_count,) * 4
        assert [clause["position"] for clause in case["clauses"]] == list(
            range(1, clause_count + 1)
        )
        assert {clause["word_count"] for clause in case["clauses"]} == {20}
    assert len(fake.prompts) == 8 * CASE_PROMPTS + 8


def test_db_the_report_holds_every_row_the_full_commit_and_no_key(evaluate, tmp_path):
    # The first case's second sentence is removed by the second check, which names one part.
    replies = [GOOD_REPLY, NOTHING_UNSTATED, UNSTATED_DEADLINE, *SIMPLE_ANSWER, *CASE_ANSWER * 7]
    fake = model(replies + contract_replies(), CASE_VERDICTS * 8)

    run = evaluate(fake, suite())

    path = tmp_path / f"evaluation-{run.created_at.astimezone(UTC):%Y-%m-%d}-{run.id[5:13]}.md"
    assert list(tmp_path.iterdir()) == [path]
    markdown = path.read_text(encoding="utf-8")
    assert markdown == run.report_markdown
    assert len(table_rows(markdown, "Retrieval")) == 10
    assert len(table_rows(markdown, "Answers")) == 8
    assert len(table_rows(markdown, "Contracts")) == 2
    assert f"- Commit: {RUN_COMMIT}\n" in markdown
    first_case = markdown.split("\n### ")[1]
    assert first_case.startswith(SUITE["answer_cases"][0]["label"])
    assert f"1. {GOOD_DRAFT[0].sentence} [1]\n" in first_case
    assert f"- {GOOD_DRAFT[1].sentence}\n" in first_case
    assert (
        "  Removed: The cited sources do not state part of the sentence. Not stated by the "
        "sources: the 45-day deadline.\n"
    ) in first_case
    assert KEY_MARKER not in markdown
    assert "sk-" not in markdown
    assert len(fake.prompts) == 8 * CASE_PROMPTS + 8


def test_db_a_model_error_fails_its_case_with_a_safe_error_and_the_run_completes(evaluate):
    unavailable = ModelUnavailableError("the provider's own words")
    # The first case's Detailed draft fails; its Simple answer still runs and passes.
    fake = model(
        [unavailable, *SIMPLE_ANSWER, *CASE_ANSWER * 7, *contract_replies()],
        SIMPLE_VERDICTS + CASE_VERDICTS * 7,
    )

    run = evaluate(fake, suite())

    assert run.status == "completed"
    case = run.detail["answer_cases"][0]
    assert case["status"] == "failed"
    assert case["error"] == {
        "code": "model_unavailable",
        "message": ERROR_MESSAGES["model_unavailable"],
        "retryable": True,
        "details": [],
    }
    assert (case["answer"], case["answer_text"], case["word_count"]) == (None, None, None)
    assert (case["every_sentence_cited"], case["within_200_words"]) == (False, False)
    assert case["advice_check"] == "unavailable"
    assert case["readability"] == {
        "formula": "Flesch-Kincaid",
        "grade": None,
        "status": "unavailable",
    }
    answers = run.summary["answers"]
    assert (answers["total"], answers["all_sentences_cited"]) == (8, 7)
    assert (answers["within_200_words"], answers["advice_not_flagged"]) == (7, 7)
    assert answers["readability_measured_cases"] == 7
    assert "the provider's own words" not in run.report_markdown + json.dumps(run.detail)
    assert len(fake.prompts) == 1 + 3 + 7 * CASE_PROMPTS + 8


def test_db_an_answer_without_sentences_fails_without_an_error_and_has_no_grade(evaluate):
    fake = model(
        ['{"sentences": []}', *SIMPLE_ANSWER, *CASE_ANSWER * 7, *contract_replies()],
        SIMPLE_VERDICTS + CASE_VERDICTS * 7,
    )

    run = evaluate(fake, suite())

    case = run.detail["answer_cases"][0]
    assert case["status"] == "failed"
    assert case["error"] is None
    assert case["answer"]["status"] == "insufficient_support"
    assert case["answer"]["sentences"] == []
    assert case["answer"]["message"] == NO_SUPPORT_MESSAGE
    assert case["answer"]["advice_check"] is None
    assert case["answer_text"] is None
    # Nothing to cite, to count or to check: no gate passes on an empty answer.
    assert (case["every_sentence_cited"], case["within_200_words"]) == (False, False)
    assert case["advice_check"] == "unavailable"
    assert case["readability"] == {
        "formula": "Flesch-Kincaid",
        "grade": None,
        "status": "unavailable",
    }
    answers = run.summary["answers"]
    assert answers["readability_measured_cases"] == 7  # left out of the average
    assert answers["average_grade"] == 15.5
    assert (answers["all_sentences_cited"], answers["advice_not_flagged"]) == (7, 7)
    assert len(fake.prompts) == 1 + 3 + 7 * CASE_PROMPTS + 8


def test_db_a_failure_outside_a_case_fails_the_run_and_is_raised_again(session, evaluate, tmp_path):
    def broken_benchmark(db):
        raise RuntimeError("the corpus is missing")

    cases = suite()
    fake = model([], [])

    with pytest.raises(RuntimeError, match="the corpus is missing"):
        evaluate(fake, cases, benchmark=broken_benchmark)

    row = stored(session, cases)
    assert row.status == "failed"
    assert row.completed_at is not None
    assert row.error == {
        "code": "internal_error",
        "message": ERROR_MESSAGES["internal_error"],
        "retryable": False,
        "details": [],
    }
    assert (row.summary, row.detail, row.report_markdown) == (None, None, None)
    assert list(tmp_path.iterdir()) == []
    assert fake.prompts == []


def test_db_a_case_whose_search_finds_nothing_fails_without_a_model_call(evaluate):
    searched = []

    def finds_nothing(db, text, jurisdiction):
        searched.append((text, jurisdiction))
        return []

    case = SUITE["answer_cases"][0]
    fake = model([], [])

    run = evaluate(fake, suite(answer_cases=[case], contract_cases=[]), search=finds_nothing)

    # The search text of a user's request: the description, then each fact on its own line.
    assert searched == [("\n".join([case["description"], *case["facts"]]), case["jurisdiction"])]
    result = run.detail["answer_cases"][0]
    assert result["status"] == "failed"
    assert result["error"] == {
        "code": "no_retrieval_results",
        "message": ERROR_MESSAGES["no_retrieval_results"],
        "retryable": False,
        "details": [],
    }
    # Failed in the Simple style too, with the same error and no grade.
    assert result["simple"]["status"] == "failed"
    assert result["simple"]["error"] == result["error"]
    assert result["simple"]["longest_sentence_words"] is None
    assert result["simple"]["readability"]["grade"] is None
    assert fake.prompts == []
    assert fake.judged == []


def test_db_a_check_that_times_out_fails_its_case_as_validation_unavailable(evaluate):
    # The Detailed first sentence's support check times out; the Simple answer then runs.
    fake = model([GOOD_REPLY, *SIMPLE_ANSWER], [ModelTimeoutError(), *SIMPLE_VERDICTS])

    run = evaluate(fake, suite(answer_cases=SUITE["answer_cases"][:1], contract_cases=[]))

    case = run.detail["answer_cases"][0]
    assert case["status"] == "failed"
    assert case["error"] == {
        "code": "validation_unavailable",
        "message": ERROR_MESSAGES["validation_unavailable"],
        "retryable": True,
        "details": [],
    }
    # The Detailed draft and one judge call, then the Simple answer's three calls and two.
    assert (len(fake.prompts), len(fake.judged)) == (1 + 3, 1 + 2)
    assert case["simple"]["status"] == "passed"


def test_db_a_run_answers_every_case_in_both_styles_from_one_search(evaluate):
    searched = []

    def counting_search(db, text, jurisdiction):
        searched.append(text)
        return fake_search_passages(db, text, jurisdiction)

    fake = good_model()

    run = evaluate(fake, suite(), search=counting_search)

    assert len(searched) == 8  # one search per case, for both styles
    passages = fake_search_passages(None, "", "")
    for number, case in enumerate(SUITE["answer_cases"]):
        # Each case's calls: the Detailed draft and its checks, then the Simple draft and its.
        first = number * CASE_PROMPTS
        assert fake.prompts[first] == build_prompt(case["facts"], passages)
        assert fake.prompts[first + 3] == build_prompt(case["facts"], passages, 100, SIMPLE)
    for case in run.detail["answer_cases"]:
        assert case["status"] == "passed"
        simple = case["simple"]
        assert simple["status"] == "passed"
        assert simple["error"] is None
        assert simple["answer_text"] == " ".join(sentence.sentence for sentence in SIMPLE_DRAFT)
        assert (simple["word_count"], simple["longest_sentence_words"]) == (40, 22)
        assert (simple["within_word_limit"], simple["within_sentence_limit"]) == (True, True)
        assert simple["readability"]["grade"] == SIMPLE_GRADE


def test_db_a_model_error_in_the_simple_style_fails_only_that_style(evaluate):
    # The Detailed answer passes; the Simple draft times out.
    fake = model([*GOOD_ANSWER, ModelTimeoutError()], GOOD_VERDICTS)

    run = evaluate(fake, suite(answer_cases=SUITE["answer_cases"][:1], contract_cases=[]))

    case = run.detail["answer_cases"][0]
    assert case["status"] == "passed"
    assert case["error"] is None
    simple = case["simple"]
    assert simple["status"] == "failed"
    assert simple["error"] == {
        "code": "generation_timeout",
        "message": ERROR_MESSAGES["generation_timeout"],
        "retryable": True,
        "details": [],
    }
    assert (simple["answer"], simple["word_count"], simple["longest_sentence_words"]) == (
        None,
        None,
        None,
    )
    # No case passed in both styles: nothing is paired, and the averages are null.
    assert run.summary["answers"]["simple"]["comparison"] == {
        "paired_cases": 0,
        "detailed_average": None,
        "simple_average": None,
        "simple_is_lower": None,
    }
    assert len(fake.prompts) == 3 + 1


def test_db_the_comparison_leaves_out_a_case_that_failed_in_either_style(evaluate):
    empty = '{"sentences": []}'
    # The unpaired cases carry other grades than the paired one, so that an average over every
    # graded case would differ from the paired averages.
    replies = [
        *CASE_ANSWER,  # the first case passes in both styles: 15.5 and 10.2
        empty,  # the second fails in the Detailed style (no sentence kept) ...
        *OTHER_SIMPLE_ANSWER,  # ... and passes in the Simple one at grade 4.9
        *SIMPLE_ANSWER,  # the third passes in the Detailed style at grade 10.2 ...
        empty,  # ... and fails in the Simple one
    ]
    verdicts = CASE_VERDICTS + SIMPLE_VERDICTS + SIMPLE_VERDICTS
    fake = model(replies, verdicts)

    run = evaluate(fake, suite(answer_cases=SUITE["answer_cases"][:3], contract_cases=[]))

    statuses = [(case["status"], case["simple"]["status"]) for case in run.detail["answer_cases"]]
    assert statuses == [("passed", "passed"), ("failed", "passed"), ("passed", "failed")]
    simple = run.summary["answers"]["simple"]
    # Only the first case is paired: each average is over that case alone.
    assert simple["comparison"] == {
        "paired_cases": 1,
        "detailed_average": 15.5,
        "simple_average": SIMPLE_GRADE,
        "simple_is_lower": True,
    }
    # The Simple scores themselves count every case, and their own average is over every graded
    # Simple answer: 10.2 and 4.9.
    assert (simple["all_sentences_cited"], simple["readability_measured_cases"]) == (2, 2)
    assert simple["average_grade"] == 7.5
    # Likewise the Detailed average of every graded case: 15.5 and 10.2.
    assert run.summary["answers"]["average_grade"] == 12.8
    assert (fake.replies, fake.verdicts) == ([], [])


def test_db_equal_averages_are_not_lower(evaluate):
    # Both styles keep SIMPLE_DRAFT's two sentences (Detailed has no sentence cap), so the two
    # averages are equal.
    fake = model([*SIMPLE_ANSWER, *SIMPLE_ANSWER], SIMPLE_VERDICTS + SIMPLE_VERDICTS)

    run = evaluate(fake, suite(answer_cases=SUITE["answer_cases"][:1], contract_cases=[]))

    assert run.summary["answers"]["simple"]["comparison"] == {
        "paired_cases": 1,
        "detailed_average": SIMPLE_GRADE,
        "simple_average": SIMPLE_GRADE,
        "simple_is_lower": False,
    }


# --- The Simple caps in a run (T-142) ------------------------------------------------------------

# A sentence one word over the Simple cap of 25, citing a passage of the fixture.
LONG_SIMPLE_SENTENCE = (
    "A landlord must return a security deposit to the tenant within forty-five days after the "
    "rental agreement ends and the tenant gives back the whole unit."
)
# A Simple draft with that sentence beside SIMPLE_DRAFT's first one (22 words).
LONG_SIMPLE_REPLY = json.dumps(
    {
        "sentences": [
            {"sentence": LONG_SIMPLE_SENTENCE, "source_ids": ["1637"]},
            SIMPLE_DRAFT[0].model_dump(),
        ]
    }
)


def test_db_a_simple_sentence_still_over_the_cap_after_the_retry_is_removed_and_stored(evaluate):
    assert word_count([LONG_SIMPLE_SENTENCE]) == 26
    # The Detailed answer, then the Simple draft twice over the cap (the retry), then the checks
    # of its one sentence within the cap: the long one costs no judge call.
    replies = [*GOOD_ANSWER, LONG_SIMPLE_REPLY, LONG_SIMPLE_REPLY, NOTHING_UNSTATED]
    fake = model(replies, [*GOOD_VERDICTS, SUPPORTED])

    run = evaluate(fake, suite(answer_cases=SUITE["answer_cases"][:1], contract_cases=[]))

    simple = run.detail["answer_cases"][0]["simple"]
    kept = [sentence["text"] for sentence in simple["answer"]["sentences"]]
    assert kept == [SIMPLE_DRAFT[0].sentence]
    [removed] = simple["answer"]["validation_report"]["removed_sentences"]
    assert removed["sentence_id"] == "sent_1"
    assert removed["text"] == LONG_SIMPLE_SENTENCE
    assert [reason["code"] for reason in removed["reasons"]] == ["sentence_length_exceeded"]
    assert (simple["word_count"], simple["longest_sentence_words"]) == (22, 22)
    assert (simple["within_word_limit"], simple["within_sentence_limit"]) == (True, True)
    assert simple["status"] == "passed"
    assert (fake.replies, fake.verdicts) == ([], [])


def test_db_a_simple_answer_without_sentences_is_measured_as_0_and_counted_as_not_met(evaluate):
    # The first case passes in both styles; the second keeps no Simple sentence.
    replies = [*CASE_ANSWER, *GOOD_ANSWER, '{"sentences": []}']
    fake = model(replies, CASE_VERDICTS + GOOD_VERDICTS)

    run = evaluate(fake, suite(answer_cases=SUITE["answer_cases"][:2], contract_cases=[]))

    simple = run.detail["answer_cases"][1]["simple"]
    assert simple["status"] == "failed"
    assert simple["error"] is None
    assert (simple["word_count"], simple["longest_sentence_words"]) == (0, 0)  # not null
    assert (simple["within_word_limit"], simple["within_sentence_limit"]) == (False, False)
    assert simple["readability"]["grade"] is None
    scores = run.summary["answers"]["simple"]
    # Each count is out of every case: the empty answer meets none of them.
    assert (
        scores["all_sentences_cited"],
        scores["within_word_limit"],
        scores["within_sentence_limit"],
        scores["advice_not_flagged"],
        scores["readability_measured_cases"],
    ) == (1, 1, 1, 1, 1)
    assert run.summary["answers"]["total"] == 2


# --- Both styles in the report (T-142) -----------------------------------------------------------


def test_db_the_report_shows_both_styles_and_the_paired_averages(evaluate):
    run = evaluate(good_model(2), suite(answer_cases=SUITE["answer_cases"][:2], contract_cases=[]))

    markdown = run.report_markdown
    assert (
        "| Case | Status | Words | Every sentence cited | Within 200 words | Advice check | "
        "Grade | Simple words | Simple longest sentence | Simple grade |\n"
    ) in markdown
    rows = table_rows(markdown, "Answers")
    assert len(rows) == 2
    assert all(row.endswith("| 40 | 22 | 10.2 (above target) |") for row in rows)
    # Under each case: the Detailed answer, then the "Simple style:" block with the Simple one.
    for case in SUITE["answer_cases"][:2]:
        block = markdown.split(f"\n### {case['label']}\n", 1)[1].split("\n### ", 1)[0]
        block = block.split("\n## ", 1)[0]
        detailed, simple = block.split("\nSimple style:\n", 1)
        assert f"1. {GOOD_DRAFT[0].sentence} [1]\n" in detailed
        assert SIMPLE_DRAFT[0].sentence not in detailed
        assert f"1. {SIMPLE_DRAFT[0].sentence} [1]\n" in simple
        assert f"2. {SIMPLE_DRAFT[1].sentence} [2]\n" in simple
        assert GOOD_DRAFT[0].sentence not in simple
    assert "- Simple answers with every sentence cited: 2 of 2\n" in markdown
    assert "- Simple answers within 120 words: 2 of 2\n" in markdown
    assert "- Simple answers within 25 words a sentence: 2 of 2\n" in markdown
    assert "- Simple answers not flagged by the advice check: 2 of 2\n" in markdown
    assert (
        "- Average grade over the 2 cases that passed in both styles: Detailed 15.5, Simple "
        "10.2. Simple lower: yes\n"
    ) in markdown


def test_db_the_report_says_when_the_simple_average_is_not_lower(evaluate):
    # Both styles keep SIMPLE_DRAFT's sentences: equal averages are not lower.
    fake = model([*SIMPLE_ANSWER, *SIMPLE_ANSWER], SIMPLE_VERDICTS + SIMPLE_VERDICTS)

    run = evaluate(fake, suite(answer_cases=SUITE["answer_cases"][:1], contract_cases=[]))

    assert (
        "- Average grade over the 1 cases that passed in both styles: Detailed 10.2, Simple "
        "10.2. Simple lower: no\n"
    ) in run.report_markdown


def test_db_the_report_says_when_no_case_passed_in_both_styles(evaluate):
    fake = model([*GOOD_ANSWER, '{"sentences": []}'], GOOD_VERDICTS)

    run = evaluate(fake, suite(answer_cases=SUITE["answer_cases"][:1], contract_cases=[]))

    assert "- No case passed in both styles.\n" in run.report_markdown
    assert "Average grade over" not in run.report_markdown


def test_db_a_report_of_a_run_without_simple_results_names_no_simple_style(evaluate):
    run = evaluate(good_model(1), suite(answer_cases=SUITE["answer_cases"][:1], contract_cases=[]))
    # The same run as one stored before T-140 holds it: without the "simple" keys.
    answers = {key: value for key, value in run.summary["answers"].items() if key != "simple"}
    cases = [
        {key: value for key, value in case.items() if key != "simple"}
        for case in run.detail["answer_cases"]
    ]

    markdown = render_report(
        run, {**run.summary, "answers": answers}, {**run.detail, "answer_cases": cases}
    )

    assert "Simple" not in markdown
    assert (
        "| Case | Status | Words | Every sentence cited | Within 200 words | Advice check | "
        "Grade |\n"
    ) in markdown


def test_db_a_contract_batch_that_times_out_ends_its_case_with_the_rest_unexplained(evaluate):
    lease_replies = contract_replies()[:4]
    # The lease's first batch is explained; its second times out.
    fake = model([lease_replies[0], ModelTimeoutError()], [])

    run = evaluate(fake, suite(answer_cases=[], contract_cases=SUITE["contract_cases"][:1]))

    case = run.detail["contract_cases"][0]
    assert case["status"] == "failed"
    assert case["error"] == {
        "code": "explanation_timeout",
        "message": ERROR_MESSAGES["explanation_timeout"],
        "retryable": True,
        "details": [],
    }
    assert (case["total_clauses"], case["explained_clauses"]) == (LEASE_CLAUSES, 10)
    assert case["clauses"][10] == {
        "position": 11,
        "text": case["clauses"][10]["text"],
        "explanation": None,
        "word_count": None,
        "advice_check": "unavailable",
    }
    assert run.summary["contracts"] == {"passed": 0, "total": 1}
    assert len(fake.prompts) == 2


# --- The command ---------------------------------------------------------------------------------


def completed_run(**changes) -> EvaluationRun:
    """A completed run in memory, as run_evaluation returns it, with every gate passed unless
    `changes` say otherwise (retrieval_result, answer_status, simple_status, simple_is_lower,
    contract_status, or without_simple for a run stored before T-140)."""
    simple_scores = {
        "all_sentences_cited": 8,
        "within_word_limit": 8,
        "within_sentence_limit": 8,
        "advice_not_flagged": 8,
        "max_words": 120,
        "max_sentence_words": 25,
        "average_grade": SIMPLE_GRADE,
        "readability_measured_cases": 8,
        "comparison": {
            "paired_cases": 8,
            "detailed_average": 15.5,
            "simple_average": SIMPLE_GRADE,
            "simple_is_lower": changes.get("simple_is_lower", True),
        },
    }
    answer_cases = [
        {
            "status": changes.get("answer_status", "passed"),
            "simple": {"status": changes.get("simple_status", "passed")},
        }
    ] + [{"status": "passed", "simple": {"status": "passed"}}] * 7
    if changes.get("without_simple"):
        simple_scores = None
        answer_cases = [{"status": "passed", "simple": None}] * 8
    return EvaluationRun(
        id="eval_0123456789abcdef0123456789abcdef",
        status="completed",
        created_at=datetime(2026, 11, 2, 15, 0, tzinfo=UTC),
        git_commit=RUN_COMMIT,
        working_tree_dirty=False,
        suite_version=SUITE["suite_version"],
        summary={
            "retrieval": {
                "passed": 8,
                "total": 10,
                "required": 8,
                "top_n": 5,
                "result": changes.get("retrieval_result", "pass"),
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
                "simple": simple_scores,
            },
            "contracts": {"passed": 2, "total": 2},
        },
        detail={
            "retrieval_cases": [],
            "answer_cases": answer_cases,
            "contract_cases": [{"status": changes.get("contract_status", "passed")}]
            + [{"status": "passed"}],
        },
    )


def fake_genai_client() -> PurdueGenAiClient:
    """A real client object (a frozen dataclass, as dataclasses.replace needs) that never calls."""
    return PurdueGenAiClient(api_key="fake-genai-key", model="m", base_url="http://localhost")


@pytest.fixture
def command_calls(monkeypatch: pytest.MonkeyPatch) -> list[dict]:
    """The command without a database or a key; each test replaces run_evaluation, and the
    arguments of each call are kept here."""
    monkeypatch.setattr(command, "SessionLocal", lambda: nullcontext(None))
    monkeypatch.setattr(command, "client_from_settings", fake_genai_client)
    monkeypatch.setattr(command, "job_client", fake_genai_client)
    return []


def test_the_command_exits_0_and_prints_the_run_when_every_gate_passed(
    command_calls, monkeypatch, tmp_path, capsys
):
    def run_evaluation(db, **arguments):
        command_calls.append(arguments)
        return completed_run()

    monkeypatch.setattr(command, "run_evaluation", run_evaluation)

    assert command.main(["--out", str(tmp_path)]) == 0

    [arguments] = command_calls
    assert arguments["answer_client"].wait_ceiling is None  # a job waits its turn, however long
    assert arguments["cases"] == SUITE
    assert arguments["fixtures_dir"].resolve() == CONTRACTS_DIR.resolve()
    assert arguments["out_dir"] == tmp_path
    printed = capsys.readouterr().out
    assert "Evaluation run eval_0123456789abcdef0123456789abcdef: completed\n" in printed
    assert f"Report: {tmp_path / 'evaluation-2026-11-02-01234567.md'}\n" in printed
    assert "Retrieval: 8 of 10 found in the top 5 (pass)\n" in printed
    assert "Contracts passed: 2 of 2\n" in printed
    assert "fake-genai-key" not in printed


@pytest.mark.parametrize(
    "failed_gate",
    [
        {"retrieval_result": "fail"},
        {"answer_status": "failed"},
        {"contract_status": "failed"},
        {"simple_status": "failed"},  # T-140: a case that failed in the Simple style
        {"simple_is_lower": False},  # T-140: the Simple average is not lower
        {"without_simple": True},  # T-140: a run that measured no Simple style
    ],
    ids=[
        "retrieval",
        "answer case",
        "contract",
        "simple case",
        "simple not lower",
        "no simple results",
    ],
)
def test_the_command_exits_3_when_the_run_completed_but_a_gate_failed(
    failed_gate, command_calls, monkeypatch, tmp_path
):
    monkeypatch.setattr(
        command, "run_evaluation", lambda db, **arguments: completed_run(**failed_gate)
    )

    assert command.main(["--out", str(tmp_path)]) == 3


def test_the_command_prints_the_simple_counts_and_the_paired_averages(
    command_calls, monkeypatch, tmp_path, capsys
):
    monkeypatch.setattr(command, "run_evaluation", lambda db, **arguments: completed_run())

    assert command.main(["--out", str(tmp_path)]) == 0

    printed = capsys.readouterr().out
    assert "Simple, within 120 words: 8 of 8\n" in printed
    assert "Simple, within 25 words a sentence: 8 of 8\n" in printed
    assert (
        "Average grade over the 8 cases that passed in both styles: Detailed 15.5, Simple 10.2\n"
    ) in printed


def test_the_command_says_so_when_no_case_passed_in_both_styles(
    command_calls, monkeypatch, tmp_path, capsys
):
    run = completed_run()
    run.summary["answers"]["simple"]["comparison"] = {
        "paired_cases": 0,
        "detailed_average": None,
        "simple_average": None,
        "simple_is_lower": None,
    }
    monkeypatch.setattr(command, "run_evaluation", lambda db, **arguments: run)

    command.main(["--out", str(tmp_path)])

    printed = capsys.readouterr().out
    assert "No case passed in both styles.\n" in printed
    assert "Average grade over" not in printed


def test_the_command_exits_1_and_logs_when_the_run_failed(
    command_calls, monkeypatch, tmp_path, caplog
):
    def run_evaluation(db, **arguments):
        raise RuntimeError("the database is down")

    monkeypatch.setattr(command, "run_evaluation", run_evaluation)

    assert command.main(["--out", str(tmp_path)]) == 1

    assert "The evaluation run failed" in caplog.text


def test_the_report_folder_is_git_ignored_by_default():
    assert command.build_parser().parse_args([]).out == command.BACKEND_DIR / "data/evaluations"


# --- The suite -----------------------------------------------------------------------------------


def test_the_suite_has_eight_answer_cases_four_per_jurisdiction_and_two_contracts():
    assert len(SUITE["suite_version"]) <= 32  # app.evaluation_runs.suite_version
    answer_cases = SUITE["answer_cases"]
    assert len(answer_cases) == 8
    assert sorted(case["jurisdiction"] for case in answer_cases) == ["US-FED"] * 4 + ["US-IN"] * 4
    assert len({case["case_id"] for case in answer_cases}) == 8
    for case in answer_cases:
        assert case["label"]
        # The intake's limits (03_documents/05 API Contract.md, sections 1 and 3).
        assert 20 <= len(case["description"]) <= 2000
        assert 1 <= len(case["facts"]) <= 20
        assert all(1 <= len(fact) <= 500 for fact in case["facts"])
    contract_cases = SUITE["contract_cases"]
    assert len(contract_cases) == 2
    assert len({case["case_id"] for case in contract_cases}) == 2
    assert all((CONTRACTS_DIR / case["file"]).is_file() for case in contract_cases)
