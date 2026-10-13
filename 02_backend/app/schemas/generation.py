"""The request and response of POST /research/generate, and the sentence and citation objects
of the finished answer it returns (03_documents/05 API Contract.md, section 5).

They keep the contract's conventions: snake_case names and ids as opaque strings. The two
optional fields of Citation, citation and title, are not in the contract: they carry the
passage's name to the page (Noah, 2026-10-12). A client written to the contract can ignore them.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints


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
    citation: str  # the passage's citation, such as "Ind. Code § 32-31-3-12"
    title: str  # the passage's heading, or the case name


class AnswerSentence(BaseModel):
    """One sentence of the finished answer with its citations, at least one each."""

    model_config = ConfigDict(extra="forbid")

    sentence_id: str  # "sent_1": the sentence's place in the answer
    text: str
    citations: list[Citation]


class GenerateRequest(BaseModel):
    """The body of POST /research/generate: the retrieval to answer from."""

    model_config = ConfigDict(extra="forbid")

    retrieval_id: Annotated[str, StringConstraints(min_length=1, strict=True)]


class GenerateResponse(BaseModel):
    """The finished answer for a retrieval. status is "answered" with at least one sentence, or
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
    message: str | None = None  # only with insufficient_support
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."
    case_treatment_notice: Literal[
        "Jurix does not verify whether a cited case has been overruled or superseded."
    ] = "Jurix does not verify whether a cited case has been overruled or superseded."
