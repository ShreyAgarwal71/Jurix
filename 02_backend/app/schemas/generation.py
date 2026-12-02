"""The request and response of POST /research/generate, which GET /answers/{answer_id} returns
again, and the sentence, citation and validation report objects of the finished answer
(03_documents/05 API Contract.md, sections 5 and 16).

They keep the contract's conventions: snake_case names and ids as opaque strings. Four fields
are not in the contract: Citation's citation and title carry the passage's name to the page
(Noah, 2026-10-12), RemovedCitation's citation names a dropped passage the same way, and
RemovalReason's unstated holds the parts the second check named (T-86). A client written to the
contract can ignore them.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.cannot_answer import CannotAnswer
from app.schemas.feedback import FeedbackResponse
from app.schemas.retrieval import RetrievalHit
from app.schemas.urgency import UrgencyResponse


class Citation(BaseModel):
    """One numbered citation of a sentence: the page shows [citation_number] as a link to the
    source and lists the sources by number.
    """

    model_config = ConfigDict(extra="forbid")

    # 1 for the first passage cited in the answer, 2 for the next new one, and the same number
    # every time a passage is cited again.
    citation_number: int
    source_id: str
    # True means the citation passed the checks the server runs; number_citations in
    # app/services/generation.py says which checks those are today. No default: a citation
    # must never look validated by accident.
    validated: bool
    # "passed" on an answer finished by both citation checks (validation_version "two_check_v1");
    # None on a legacy answer, stored before the second check existed (contract, section 16).
    support_check: Literal["passed"] | None = None
    independent_check: Literal["passed"] | None = None
    citation: str  # the passage's citation, such as "Ind. Code § 32-31-3-12"
    title: str  # the passage's heading, or the case name


class AnswerSentence(BaseModel):
    """One sentence of the finished answer with its citations, at least one each."""

    model_config = ConfigDict(extra="forbid")

    sentence_id: str  # "sent_1": the sentence's place among the draft's candidate sentences
    text: str
    citations: list[Citation]


# --- The validation report (contract, section 16; T-86) ------------------------------------------

# Why a candidate sentence was removed, one code per check of finish_answer
# (app/services/generation.py), in the order the checks run.
SentenceReasonCode = Literal[
    "sentence_length_exceeded",  # the style's sentence cap (T-140), checked first
    "no_citation",
    "source_not_in_results",
    "no_supported_citation",
    "support_check_failed",
    "independent_check_failed",
    "advice_check_flagged",
    "word_limit_exceeded",
]
# Why one citation was dropped from a sentence: its id is no passage of the retrieval, or the
# judge found that the passage states no part of the sentence.
CitationRemovalCode = Literal["source_not_in_results", "citation_not_supported"]


class RemovalReason(BaseModel):
    """Why a sentence was removed: a code, the fixed message the page shows for it, and, for
    independent_check_failed, the parts of the sentence the second check named as unstated.
    """

    model_config = ConfigDict(extra="forbid")

    code: SentenceReasonCode
    source_id: str | None  # the contract allows a source here; every check today names none
    message: str
    # The judge's own words (T-86): stored private research content, never logged.
    unstated: list[str] = []


class RemovedSentence(BaseModel):
    """A candidate sentence that is not in the answer, with the reason it was removed."""

    model_config = ConfigDict(extra="forbid")

    sentence_id: str  # its place among the candidates, as a kept sentence's id is
    text: str
    reasons: list[RemovalReason]


class RemovedCitation(BaseModel):
    """A citation dropped from a sentence, whether the sentence was kept or removed."""

    model_config = ConfigDict(extra="forbid")

    sentence_id: str
    source_id: str
    original_citation_number: int | None  # always None: the draft cites ids, never numbers
    citation: str | None  # the passage's citation; None for an id that is no passage
    code: CitationRemovalCode
    message: str


class ValidationReport(BaseModel):
    """What the checks removed from an answer, stored with it and returned with it.

    The contract's invariants (section 16): candidate_sentence_count is kept_sentence_count plus
    removed_sentence_count; kept_sentence_count is the number of the answer's sentences;
    removed_sentence_count is the number of removed_sentences, a sentence removed for several
    reasons counting once; removed_citation_count is the number of removed_citations, each a
    citation that failed a check, never one that went only because its sentence was removed.
    """

    model_config = ConfigDict(extra="forbid")

    candidate_sentence_count: int
    kept_sentence_count: int
    removed_sentence_count: int
    removed_citation_count: int
    removed_sentences: list[RemovedSentence]  # in the draft's order
    removed_citations: list[RemovedCitation]


# The two answer styles (T-141): the keys of STYLE_LIMITS in app/services/generation.py.
AnswerStyle = Literal["detailed", "simple"]


class GenerateRequest(BaseModel):
    """The body of POST /research/generate: the retrieval to answer from."""

    model_config = ConfigDict(extra="forbid")

    retrieval_id: Annotated[str, StringConstraints(min_length=1, strict=True)]


class GenerateResponse(BaseModel):
    """The finished answer for a retrieval, from POST /research/generate or, stored, from
    GET /answers/{answer_id}. status is "answered" with at least one sentence, or
    "insufficient_support" with none, word_count 0 and the contract's message.
    """

    model_config = ConfigDict(extra="forbid")

    answer_id: str
    query_id: str
    retrieval_id: str
    facts_revision: int
    status: Literal["answered", "insufficient_support"]
    sentences: list[AnswerSentence]
    word_count: int
    # The style the answer was written in, stored with it (T-141), and the word count of its
    # longest sentence, counted as word_count is: 0 when the answer has no sentence.
    answer_style: AnswerStyle
    longest_sentence_words: int
    message: str | None = None  # only with insufficient_support
    # "two_check_v1" for an answer finished by both citation checks, with its report; "legacy"
    # for one stored before T-86, which has no report and null checks (contract, section 16).
    validation_version: Literal["two_check_v1", "legacy"]
    validation_report: ValidationReport | None
    # "not_flagged" when a two-check answer has sentences: the advice rules passed each one.
    advice_check: Literal["not_flagged"] | None
    urgency: UrgencyResponse
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."
    case_treatment_notice: Literal[
        "Jurix does not verify whether a cited case has been overruled or superseded."
    ] = "Jurix does not verify whether a cited case has been overruled or superseded."
    cannot_answer: CannotAnswer | None = None
    available_sources: list[RetrievalHit] = Field(default_factory=list)
    my_feedback: FeedbackResponse | None = None
