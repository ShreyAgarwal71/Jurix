"""The glossary's shapes: one entry of glossary_terms.json, and the answer of GET /glossary."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.glossary_term import MAX_TERM_LENGTH

# A definition is short enough to read in a tooltip (contract section 25).
MAX_DEFINITION_WORDS = 40


class GlossaryEntry(BaseModel):
    """One glossary term: the file's entry, and one item of GET /glossary's `terms`."""

    model_config = ConfigDict(extra="forbid")

    term: str = Field(min_length=1, max_length=MAX_TERM_LENGTH)
    definition: str
    see_also: list[str] = []

    @field_validator("definition")
    @classmethod
    def definition_has_1_to_40_words(cls, definition: str) -> str:
        # words are counted as the pieces between whitespace
        word_count = len(definition.split())
        if word_count < 1 or word_count > MAX_DEFINITION_WORDS:
            raise ValueError(
                f"a definition has 1 to {MAX_DEFINITION_WORDS} words, this one has {word_count}"
            )
        return definition


class GlossaryResponse(BaseModel):
    """GET /glossary: every term, sorted alphabetically ignoring case."""

    model_config = ConfigDict(extra="forbid")

    terms: list[GlossaryEntry]
    disclaimer: Literal["Research, not legal advice."] = "Research, not legal advice."
