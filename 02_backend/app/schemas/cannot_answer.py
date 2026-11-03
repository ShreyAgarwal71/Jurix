"""Expected cannot-answer outcomes from API contract section 15."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

NO_SUPPORT_MESSAGE = (
    "The retrieved sources did not support an answer that could be validated."
)


class CannotAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: Literal["no_relevant_sources", "no_supported_answer"]
    reason: str
    message: str
    actions: list[Literal["broaden_scope", "edit_details"]]
    suggested_jurisdiction: Literal["US-IN"] | None = None


def no_relevant_sources(jurisdiction: str) -> CannotAnswer:
    if jurisdiction not in {"US-FED", "US-IN"}:
        raise ValueError(
            f"unsupported jurisdiction: {jurisdiction!r}"
        )

    federal_only = jurisdiction == "US-FED"

    return CannotAnswer(
        code="no_relevant_sources",
        reason=(
            "No source in the selected scope passed the relevance gate."
        ),
        message=(
            "Jurix cannot answer this from federal law alone"
            if federal_only
            else "Jurix found no relevant law for this description"
        ),
        actions=(
            ["broaden_scope", "edit_details"]
            if federal_only
            else ["edit_details"]
        ),
        suggested_jurisdiction="US-IN" if federal_only else None,
    )


def no_supported_answer() -> CannotAnswer:
    return CannotAnswer(
        code="no_supported_answer",
        reason=(
            "Sources were found, but no sentence passed the answer checks."
        ),
        message=NO_SUPPORT_MESSAGE,
        actions=["edit_details"],
    )