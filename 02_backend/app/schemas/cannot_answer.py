"""Expected cannot-answer outcomes from API contract section 15."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

NO_SUPPORT_MESSAGE = "The retrieved sources did not support an answer that could be validated."
FEDERAL_ONLY_MESSAGE = "Jurix cannot answer this from federal law alone"
NO_RELEVANT_SOURCES_REASON = "No source in the selected scope passed the relevance gate."
NO_SUPPORTED_ANSWER_REASON = "Sources were found, but no sentence passed the answer checks."


class CannotAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: Literal["no_relevant_sources", "no_supported_answer"]
    reason: str
    message: str
    actions: list[Literal["broaden_scope", "edit_details"]]
    suggested_jurisdiction: Literal["US-IN"] | None = None


def no_relevant_sources(jurisdiction: str) -> CannotAnswer:
    if jurisdiction not in {"US-FED", "US-IN"}:
        raise ValueError(f"unsupported jurisdiction: {jurisdiction!r}")

    federal_only = jurisdiction == "US-FED"

    return CannotAnswer(
        code="no_relevant_sources",
        reason=NO_RELEVANT_SOURCES_REASON,
        message=(
            FEDERAL_ONLY_MESSAGE
            if federal_only
            else "Jurix found no relevant law for this description"
        ),
        actions=(["broaden_scope", "edit_details"] if federal_only else ["edit_details"]),
        suggested_jurisdiction="US-IN" if federal_only else None,
    )


def no_supported_answer() -> CannotAnswer:
    return CannotAnswer(
        code="no_supported_answer",
        reason=NO_SUPPORTED_ANSWER_REASON,
        message=NO_SUPPORT_MESSAGE,
        actions=["edit_details"],
    )


# Criterion 43's sentence for a clause question, by the scope it was asked in.
CLAUSE_SCOPE_MESSAGES = {
    "US-IN": "Jurix cannot answer this from Indiana and federal law",
    "US-FED": FEDERAL_ONLY_MESSAGE,
}


def clause_cannot_answer(jurisdiction: str, sources_found: bool) -> CannotAnswer:
    """The cannot-answer object of a clause question (US-07-E).

    The same two codes and reasons as a research answer, with a message that names the scope.
    "Edit the details" is never offered: a clause question has no facts to edit. In the federal
    scope the page may offer to ask the same question again in Indiana and federal law.
    """
    if jurisdiction not in CLAUSE_SCOPE_MESSAGES:
        raise ValueError(f"unsupported jurisdiction: {jurisdiction!r}")

    federal_only = jurisdiction == "US-FED"

    return CannotAnswer(
        code="no_supported_answer" if sources_found else "no_relevant_sources",
        reason=NO_SUPPORTED_ANSWER_REASON if sources_found else NO_RELEVANT_SOURCES_REASON,
        message=CLAUSE_SCOPE_MESSAGES[jurisdiction],
        actions=["broaden_scope"] if federal_only else [],
        suggested_jurisdiction="US-IN" if federal_only else None,
    )
