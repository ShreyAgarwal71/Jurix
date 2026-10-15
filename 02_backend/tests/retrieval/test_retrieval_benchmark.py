# The 10-query benchmark (US-04-D, T-27, acceptance criterion 5): at least 8 of the questions
# in app/retrieval/benchmark_questions.json have a known relevant source in the top 5.
#
# It searches the real corpus, so it needs the Docker database with the statute corpus loaded
# (Noah's snapshot, README "Load the statute corpus from a snapshot"). Without the expected
# sections stored it's skipped, not failed: a missing corpus says nothing about retrieval.
# The same report backs the "Run benchmark" button of /admin/retrieval-benchmark.

import pytest
from sqlalchemy import func, select

from app.models import StatuteChunk
from app.retrieval.benchmark import REQUIRED, TOP_N, is_relevant, load_questions, run_benchmark


def test_questions_are_ten_with_expected_sources():
    questions = load_questions()

    assert len(questions) == 10
    assert len({question.id for question in questions}) == 10
    assert all(question.expected for question in questions)


def test_db_at_least_8_of_10_have_a_known_relevant_source_in_the_top_5(session):
    expected = {citation for question in load_questions() for citation in question.expected}
    stored = session.scalar(
        select(func.count(func.distinct(StatuteChunk.citation))).where(
            StatuteChunk.citation.in_(expected)
        )
    )
    if stored < len(expected):
        pytest.skip(f"only {stored} of {len(expected)} expected sections are stored")

    report = run_benchmark(session)

    misses = [
        f"{result.id}: rank {result.found_rank}, top {result.top_citations}"
        for result in report.results
        if not result.passed
    ]
    assert report.top_n == TOP_N
    assert report.passed_count >= REQUIRED, "\n".join(misses)


def test_a_related_section_counts_but_only_one_on_the_same_problem():
    questions = {question.id: question for question in load_questions()}
    debt, retaliation = questions["debt-collector"], questions["overtime-retaliation"]

    assert is_relevant("15 U.S.C. § 1692d", debt)  # the named section
    assert is_relevant("15 U.S.C. § 1692f", debt)  # unfair practices: same act, same problem
    assert not is_relevant("15 U.S.C. § 1692f", debt, use_related=False)
    # same act, different problem: a loose "any section of the act" rule would count it
    assert not is_relevant("29 U.S.C. § 670", retaliation)


def test_related_sections_never_repeat_the_expected_ones():
    for question in load_questions():
        assert not set(question.related) & set(question.expected), question.id
