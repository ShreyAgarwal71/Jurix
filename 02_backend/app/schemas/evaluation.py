"""The responses of GET /admin/evaluation and GET /admin/evaluation/{run_id} (US-07-H, T-90;
03_documents/05 API Contract.md, sections 7 and 18): the stored evaluation runs, their scores,
the evidence of every case and the comparison with the previous run. app/eval/runs.py builds
them from rows of app.evaluation_runs, whose summary and detail hold these shapes as JSON.

They keep the contract's conventions: snake_case names, UTC timestamps ending in Z, every null
written out, the disclaimer. A run's detail has three fields beyond the contract's list:
comparison_reason (the contract's own "suite_changed" text), report_markdown (its "stored report
content") and case_treatment_notice, which every response that can cite a court opinion carries.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.schemas.generation import AnswerSentence, ValidationReport
from app.schemas.operations import JobError
from app.schemas.retrieval_benchmark import BenchmarkResult
from app.schemas.statute_status import Timestamp

# Where a readability grade sits against the target of grade 8 to 10 (app/eval/readability.py).
ReadabilityStatus = Literal["within_target", "above_target", "below_target", "unavailable"]
# The advice check of an answer or an explanation: "unavailable" when there was no text to check.
AdviceCheck = Literal["not_flagged", "flagged", "unavailable"]
# The six scores a run is compared on (app/eval/compare.py).
MetricName = Literal[
    "retrieval_passed",
    "all_sentences_cited",
    "within_200_words",
    "advice_not_flagged",
    "contracts_passed",
    "average_readability",
]


# --- A run's scores ------------------------------------------------------------------------------


class RetrievalScore(BaseModel):
    """The benchmark questions that found a known source in the top_n results."""

    model_config = ConfigDict(extra="forbid")

    passed: int
    total: int  # 10
    required: int  # 8
    top_n: int  # 5
    result: Literal["pass", "fail"]  # pass when at least `required` passed


class ReadabilityTarget(BaseModel):
    """The target of NFR-08: grade 8 to 10 (app/eval/readability.py)."""

    model_config = ConfigDict(extra="forbid")

    min: int
    max: int


class StyleComparison(BaseModel):
    """The two styles' average grades over the paired cases: those that passed in both styles
    (the contract's "paired successful cases", section 26), so that both averages are about the
    same cases.
    """

    model_config = ConfigDict(extra="forbid")

    paired_cases: int
    # The last three are null when no case passed in both styles.
    detailed_average: float | None
    simple_average: float | None
    simple_is_lower: bool | None  # a gate of the run (app/eval/__main__.py)


class SimpleScores(BaseModel):
    """The answer cases in the Simple style (T-140): how many met each gate, out of every case,
    the limits the run measured against, the average grade of the Simple answers that have one,
    and the comparison with the Detailed style.
    """

    model_config = ConfigDict(extra="forbid")

    all_sentences_cited: int
    within_word_limit: int
    within_sentence_limit: int
    advice_not_flagged: int
    max_words: int  # 120
    max_sentence_words: int  # 25
    average_grade: float | None  # null when no Simple answer has a grade
    readability_measured_cases: int  # the cases the average is taken over
    comparison: StyleComparison


class AnswerScores(BaseModel):
    """The answer cases: how many met each gate, out of all of them (a case that could not be
    evaluated counts as a failure), and the average grade of the cases that have one. Every
    field but `simple` is about the Detailed style, the style every answer had before T-140.
    """

    model_config = ConfigDict(extra="forbid")

    total: int  # 8
    all_sentences_cited: int
    within_200_words: int
    advice_not_flagged: int
    readability_formula: Literal["Flesch-Kincaid"]
    average_grade: float | None  # null when no case has a grade
    readability_measured_cases: int  # the cases the average is taken over
    readability_target: ReadabilityTarget
    readability_status: ReadabilityStatus  # of the average grade
    # The Simple style's scores; null for a run stored before T-140, which answered in one style.
    simple: SimpleScores | None = None


class ContractScore(BaseModel):
    """The sample contracts that passed: every clause explained, within 60 words, not flagged."""

    model_config = ConfigDict(extra="forbid")

    passed: int
    total: int  # 2


class Freshness(BaseModel):
    """How the run's commit relates to the commit the API runs (app/eval/git_info.py)."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["up_to_date", "behind", "different_history", "dirty", "unknown"]
    # 0 when up to date, the commits since the run's when behind, else null.
    commits_behind: int | None


class RunSummary(BaseModel):
    """One run as the list shows it. Its scores are null until it has completed."""

    model_config = ConfigDict(extra="forbid")

    run_id: str
    status: Literal["running", "completed", "failed"]
    created_at: Timestamp
    completed_at: Timestamp  # null while the run is running
    git_commit: str | None  # the full hash; null when git could not tell
    working_tree_dirty: bool
    suite_version: str
    retrieval: RetrievalScore | None
    answers: AnswerScores | None
    contracts: ContractScore | None
    freshness: Freshness


class RunList(BaseModel):
    """The response of GET /admin/evaluation: the runs, newest first, one page at a time."""

    model_config = ConfigDict(extra="forbid")

    runs: list[RunSummary]
    next_cursor: str | None  # the cursor of the next page; null on the last one
    current_commit: str | None  # the commit the API started on; null when unknown
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."


# --- A run's evidence ----------------------------------------------------------------------------


class Readability(BaseModel):
    """One answer's grade and where it sits against the target."""

    model_config = ConfigDict(extra="forbid")

    formula: Literal["Flesch-Kincaid"]
    grade: float | None  # null for an answer without a kept sentence
    status: ReadabilityStatus


class EvaluatedAnswer(BaseModel):
    """Generation's answer for a case: the sentences the checks kept with their citations, the
    word count and the validation report of what was removed. It is not a user's stored
    answer, so it has none of that answer's ids.
    """

    model_config = ConfigDict(extra="forbid")

    status: Literal["answered", "insufficient_support"]
    sentences: list[AnswerSentence]
    word_count: int
    validation_version: Literal["two_check_v1"]
    validation_report: ValidationReport
    advice_check: Literal["not_flagged"] | None  # as a generation response: never "flagged"
    message: str | None  # the no-support message when no sentence was kept


class StyleResult(BaseModel):
    """One answer case in one style (T-140): the answer as evaluated and the result of each
    gate. It passes when it has kept sentences, every one of them cited, within the style's two
    limits and not flagged.
    """

    model_config = ConfigDict(extra="forbid")

    status: Literal["passed", "failed"]
    error: JobError | None  # the safe error of a case that could not be evaluated
    # Null for a case that could not be evaluated.
    answer: EvaluatedAnswer | None
    word_count: int | None
    # The words of the longest kept sentence: 0 for an evaluated answer without sentences, null
    # for a case that could not be evaluated (the contract, section 26).
    longest_sentence_words: int | None
    every_sentence_cited: bool
    within_word_limit: bool
    within_sentence_limit: bool
    advice_check: AdviceCheck
    readability: Readability
    answer_text: str | None  # the kept sentences joined with spaces, exactly as evaluated


class AnswerCase(BaseModel):
    """One answer case: the answer as evaluated and the result of each gate. A case passes when
    it has kept sentences, every one of them cited, within 200 words and not flagged. Every
    field but `simple` is about the Detailed style, the style every answer had before T-140.
    """

    model_config = ConfigDict(extra="forbid")

    case_id: str
    label: str
    status: Literal["passed", "failed"]
    error: JobError | None  # the safe error of a case that could not be evaluated
    # Null for a case that could not be evaluated.
    answer: EvaluatedAnswer | None
    word_count: int | None
    every_sentence_cited: bool
    within_200_words: bool
    advice_check: AdviceCheck
    readability: Readability
    answer_text: str | None  # the kept sentences joined with spaces, exactly as evaluated
    # The same case in the Simple style; null for a run stored before T-140.
    simple: StyleResult | None = None


class ContractClause(BaseModel):
    """One clause of a sample contract and its accepted explanation, if any."""

    model_config = ConfigDict(extra="forbid")

    position: int
    text: str
    explanation: str | None
    word_count: int | None  # of the explanation
    advice_check: AdviceCheck


class ContractCase(BaseModel):
    """One sample contract: how many of its clauses were explained within the rules. It passes
    when the three counts all equal total_clauses.
    """

    model_config = ConfigDict(extra="forbid")

    case_id: str
    label: str
    status: Literal["passed", "failed"]
    error: JobError | None  # the safe error of a model failure that ended the case
    total_clauses: int
    explained_clauses: int
    within_60_words: int
    advice_not_flagged: int
    clauses: list[ContractClause]


class Metric(BaseModel):
    """One score of a run against the same score of the previous run."""

    model_config = ConfigDict(extra="forbid")

    name: MetricName
    previous: int | float | None
    current: int | float | None
    direction: Literal["improved", "unchanged", "dropped", "unavailable"]
    regression: bool  # true when the score dropped


class Comparison(BaseModel):
    """A run against the newest completed run before it."""

    model_config = ConfigDict(extra="forbid")

    previous_run_id: str
    metrics: list[Metric]


class RunDetail(BaseModel):
    """The response of GET /admin/evaluation/{run_id}: the run, the evidence of every case, the
    comparison with the previous run and the stored report.
    """

    model_config = ConfigDict(extra="forbid")

    run: RunSummary
    retrieval_cases: list[BenchmarkResult]  # the benchmark's own result shape
    answer_cases: list[AnswerCase]
    contract_cases: list[ContractCase]
    comparison: Comparison | None  # null when no comparable previous run exists
    # "suite_changed" when the previous completed run used another suite: nothing is compared.
    comparison_reason: Literal["suite_changed"] | None
    report_markdown: str | None  # the report the command wrote, as stored with the run
    case_treatment_notice: Literal[
        "Jurix does not verify whether a cited case has been overruled or superseded."
    ] = "Jurix does not verify whether a cited case has been overruled or superseded."
    error: JobError | None  # a failed run's safe error
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."
