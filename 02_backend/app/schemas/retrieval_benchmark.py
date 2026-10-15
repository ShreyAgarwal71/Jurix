# The benchmark's questions and its report (US-04-D, T-27), for app/retrieval/benchmark.py,
# GET /admin/retrieval-benchmark and GET /admin/retrieval-benchmark/run. Not in the API
# contract (an admin tool), but it keeps its conventions: snake_case, timestamps in UTC ending
# in Z, the disclaimer.

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.statute_status import Timestamp


# One question, as benchmark_questions.json stores it.
class BenchmarkQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    question: str  # worded the way a user describes their situation
    jurisdiction: Literal["US-IN", "US-FED"]
    expected: list[str] = Field(min_length=1)  # the named sections
    # other sections of the same act that deal with the same problem, by exact citation; they
    # count as known relevant sources too (rule A)
    related: list[str] = []


# All the questions: the response of GET /admin/retrieval-benchmark.
class BenchmarkQuestions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    questions: list[BenchmarkQuestion]
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."


# How one question did.
class BenchmarkResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    question: str
    jurisdiction: str
    expected: list[str]
    related: list[str]
    found_rank: int | None  # best rank of a known relevant source among all hits, or None
    found_citation: str | None  # the source found at found_rank
    passed: bool  # found_rank is 1 to top_n
    top_citations: list[str]  # the citations of the top_n hits, to show what came up instead


# The whole run: the response of GET /admin/retrieval-benchmark/run.
class BenchmarkReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    results: list[BenchmarkResult]
    passed_count: int
    total: int
    required: int  # 8
    top_n: int  # 5
    passed: bool  # passed_count >= required
    ran_at: Timestamp
    seconds: float  # how long the 10 searches took
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."
