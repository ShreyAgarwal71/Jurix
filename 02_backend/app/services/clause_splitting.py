import re
from dataclasses import dataclass

CLAUSE_HEADING = re.compile(
    r"^[ \t]*"
    r"(?P<heading>"
    r"(?:"
    r"\d+\.(?!\d)"
    r"|\d+(?:\.\d+)+\.?"
    r"|\([a-zA-Z]\)"
    r"|(?i:ARTICLE|SECTION)\s+(?:[IVXLCDM]+|\d+(?:\.\d+)*)"
    r")"
    r"[ \t]+[^\n]+"
    r")",
    flags=re.MULTILINE,
)


@dataclass(frozen=True)
class SplitClause:
    """One clause extracted from the stored document text."""

    position: int
    heading: str | None
    text: str
    start_char: int
    end_char: int


def split_paragraphs(text: str) -> list[SplitClause]:
    """Split on blank lines while preserving every character."""
    if not text.strip():
        return []

    first_content = len(text) - len(text.lstrip())
    last_content_end = len(text.rstrip())

    boundaries = [0]

    for separator in re.finditer(r"\n[ \t]*\n(?:[ \t]*\n)*", text):
        next_start = separator.end()

        if separator.start() > first_content and next_start < last_content_end:
            boundaries.append(next_start)

    boundaries.append(len(text))

    clauses = []

    for index in range(len(boundaries) - 1):
        start = boundaries[index]
        end = boundaries[index + 1]

        clauses.append(
            SplitClause(
                position=index + 1,
                heading=None,
                text=text[start:end],
                start_char=start,
                end_char=end,
            )
        )

    return clauses


def split_clauses(text: str) -> list[SplitClause]:
    """Split at recognized headings, falling back to paragraphs."""
    headings = list(CLAUSE_HEADING.finditer(text))

    if not headings:
        return split_paragraphs(text)

    boundaries = [
        0,
        *[match.start() for match in headings[1:]],
        len(text),
    ]

    clauses = []

    for index, match in enumerate(headings):
        start = boundaries[index]
        end = boundaries[index + 1]

        clauses.append(
            SplitClause(
                position=index + 1,
                heading=match.group("heading").strip(),
                text=text[start:end],
                start_char=start,
                end_char=end,
            )
        )

    return clauses
