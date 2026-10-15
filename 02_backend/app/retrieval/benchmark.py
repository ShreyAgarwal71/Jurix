# The 10-question retrieval benchmark (US-04-D, T-27, acceptance criterion 5).
#
# Runs each question of benchmark_questions.json through search() (services/retrieval.py), the
# same search POST /research/retrieve uses, and checks whether a known relevant source is in the
# top 5. Passing means at least 8 of 10 do.
#
# Things to know:
# - Only retrieval runs: no intake, no fact extraction, no generation, so no LLM is called. Each
#   question costs two local embeddings and two database queries, so all 10 take about a second
#   once the embedding model is loaded.
# - A source counts by citation, so any chunk of an expected section counts as finding it.
# - A known relevant source is one of the question's `expected` sections, or one of its
#   `related` sections: the same act, the same problem (rule A, 2026-10-14).
# - The same function backs the pytest benchmark (tests/retrieval/test_retrieval_benchmark.py)
#   and the "Run benchmark" button of /admin/retrieval-benchmark.

import json
import time
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.schemas.retrieval_benchmark import (
    BenchmarkQuestion,
    BenchmarkQuestions,
    BenchmarkReport,
    BenchmarkResult,
)
from app.services.retrieval import search

QUESTIONS_FILE = Path(__file__).with_name("benchmark_questions.json")
TOP_N = 5  # "a known relevant source in the top 5 results"
REQUIRED = 8  # "at least 8" of the 10


# The benchmark questions, as stored.
# Output: the questions, in file order
# Used in: run_benchmark, routers/retrieval_benchmark.py
def load_questions() -> list[BenchmarkQuestion]:
    data = json.loads(QUESTIONS_FILE.read_text(encoding="utf-8"))
    return BenchmarkQuestions.model_validate({"questions": data["questions"]}).questions


# Runs every question and reports where its expected source ranked.
# Input: db
# Output: the report: one result per question, the number passed, and how long it took
# Used in: routers/retrieval_benchmark.py, tests/retrieval/test_retrieval_benchmark.py
# use_related=False counts only the expected sections, to see what rule A changes.
def run_benchmark(db: Session, use_related: bool = True) -> BenchmarkReport:
    started = time.perf_counter()
    results = [run_question(db, question, use_related) for question in load_questions()]
    passed = sum(result.passed for result in results)
    return BenchmarkReport(
        results=results,
        passed_count=passed,
        total=len(results),
        required=REQUIRED,
        top_n=TOP_N,
        passed=passed >= REQUIRED,
        ran_at=datetime.now(UTC),
        seconds=round(time.perf_counter() - started, 2),
    )


# Searches one question and finds the best rank of any known relevant source.
# Input: db, question, use_related
# Output: its result; found_rank is None when no known relevant source is among the hits
# Used in: run_benchmark
def run_question(
    db: Session, question: BenchmarkQuestion, use_related: bool = True
) -> BenchmarkResult:
    hits = search(db, question.question, question.jurisdiction)
    citations = [hit.candidate.row.citation for hit in hits]
    found_rank, found_citation = next(
        (
            (rank, citation)
            for rank, citation in enumerate(citations, start=1)
            if is_relevant(citation, question, use_related)
        ),
        (None, None),
    )
    return BenchmarkResult(
        id=question.id,
        question=question.question,
        jurisdiction=question.jurisdiction,
        expected=question.expected,
        related=question.related,
        found_rank=found_rank,
        found_citation=found_citation,
        passed=found_rank is not None and found_rank <= TOP_N,
        top_citations=citations[:TOP_N],
    )


# Whether a hit's citation is a known relevant source for the question: an expected section,
# or (with use_related) a related one.
# Input: citation, question, use_related
# Output: True or False
# Used in: run_question
def is_relevant(citation: str, question: BenchmarkQuestion, use_related: bool = True) -> bool:
    return citation in question.expected or (use_related and citation in question.related)
