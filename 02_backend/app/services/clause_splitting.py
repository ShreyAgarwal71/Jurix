import re
from dataclasses import dataclass
from itertools import pairwise

CLAUSE_HEADING = re.compile(
    r"^[ \t]*"
    r"(?P<heading>"
    r"(?:"
    r"\d{1,3}\.(?!\d)"
    r"|\d{1,3}(?:\.\d{1,3})+\.?"
    r"|\([a-zA-Z]\)"
    r"|(?i:ARTICLE|SECTION)[ \t]+(?:[IVXLCDM]+|\d+(?:\.\d+)*)"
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
    heading_path: tuple[str, ...] = ()
    section_position: int | None = None
    is_continuation: bool = False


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


SECTION_TARGET_CHARACTERS = 6000

# Unnumbered headings must occupy a whole paragraph block. This intentionally
# avoids treating every short wrapped PDF line as a heading.
CONNECTING_WORDS = {
    "a",
    "an",
    "and",
    "as",
    "at",
    "by",
    "for",
    "from",
    "in",
    "of",
    "on",
    "or",
    "the",
    "to",
    "with",
}
PAGE_FURNITURE = re.compile(r"\bpage\s+\d+(?:\s+of\s+\d+)?\b|https?://|www\.", re.IGNORECASE)


@dataclass(frozen=True)
class _Heading:
    start: int
    end: int
    title: str


def _looks_like_title(value: str) -> bool:
    title = " ".join(value.split())
    words = title.split()
    if not words or len(words) > 14 or len(title) > 140:
        return False
    if PAGE_FURNITURE.search(title) or re.search(r"[.!?;:]$|,|--|\b[A-Z]\.", title):
        return False
    if not re.search(r"[A-Za-z]", title) or any(c in title for c in "●•@[]"):
        return False
    if re.search(r"\d", title):
        return False
    # Sentence-case prose such as 'Rent is due monthly' is not a title.
    return all(
        word.lower() in CONNECTING_WORDS
        or not any(c.isalpha() for c in word)
        or next((c for c in word if c.isalpha()), "").isupper()
        for word in words
    )


def _without_furniture(value: str) -> str:
    return "\n".join(line for line in value.splitlines() if not PAGE_FURNITURE.search(line)).strip()


def _heading_candidates(text: str) -> list[_Heading]:
    numbered = [
        _Heading(m.start(), m.end(), m.group("heading").strip())
        for m in CLAUSE_HEADING.finditer(text)
    ]
    # A contents list contains adjacent short entries, rather than section bodies.
    # Require an explicit contents marker or dotted page leaders; adjacency alone
    # also occurs in genuine numbered contract clauses and must not suppress them.
    excluded: set[int] = set()
    index = 0
    while index < len(numbered):
        end = index + 1
        while end < len(numbered) and not _without_furniture(
            text[numbered[end - 1].end : numbered[end].start]
        ):
            end += 1
        group = numbered[index:end]
        context = text[max(0, group[0].start - 1500) : group[0].start]
        contents = re.search(r"\b(?:table\s+of\s+)?contents\b", context, re.IGNORECASE)
        if len(group) >= 3 and (
            contents or all(re.search(r"\.{2,}\s*\d+\s*$", h.title) for h in group)
        ):
            excluded.update(h.start for h in group)
        index = end
    candidates = [h for h in numbered if h.start not in excluded]
    for block in split_paragraphs(text):
        raw = block.text.strip()
        lines = raw.splitlines()
        if len(lines) <= 2 and _looks_like_title(raw):
            start = block.start_char + len(block.text) - len(block.text.lstrip())
            if not any(h.start <= start < h.end for h in numbered):
                candidates.append(_Heading(start, start + len(raw), raw))
    # Layout extraction preserves indentation. A short title centered well to
    # the right of the body margin can be a heading even without a blank line.
    for match in re.finditer(r"^( {20,})(\S[^\n]*)$", text, flags=re.MULTILINE):
        raw = match.group(2).strip()
        start = match.start(2)
        if _looks_like_title(raw) and not any(h.start <= start < h.end for h in numbered):
            candidates.append(_Heading(start, start + len(raw), raw))
    candidates = list({h.start: h for h in candidates}.values())
    candidates.sort(key=lambda h: h.start)
    # Keep a heading and its immediately following subheading with the content,
    # rather than emitting a standalone heading-only clause.
    grouped: list[_Heading] = []
    for heading in candidates:
        if (
            grouped
            and not CLAUSE_HEADING.match(grouped[-1].title)
            and text[grouped[-1].end : heading.start].strip().lower() in {"", "alias"}
        ):
            previous = grouped[-1]
            title = heading.title if CLAUSE_HEADING.match(heading.title) else previous.title
            grouped[-1] = _Heading(previous.start, heading.end, title)
        else:
            grouped.append(heading)
    return grouped


def split_clauses(text: str, layout: dict | None = None) -> list[SplitClause]:
    """Recognize section headings and preserve the full stored text partition."""
    if layout is not None:
        from app.services.document_layout import DocumentLayout, split_layout_clauses

        return split_layout_clauses(text, DocumentLayout.model_validate(layout))
    headings = _heading_candidates(text)
    if not headings:
        return split_paragraphs(text)
    boundaries = [0, *[heading.start for heading in headings[1:]], len(text)]
    clauses: list[SplitClause] = []
    for index, heading in enumerate(headings):
        start, end = boundaries[index : index + 2]
        # A missed heading must not turn a whole paper into a giant clause.
        # Break long sections only at paragraph boundaries, never by truncation.
        section = text[start:end]
        parts = split_paragraphs(section) if len(section) > SECTION_TARGET_CHARACTERS else []
        cuts = [0]
        if parts:
            for part_index, part in enumerate(parts[1:], start=1):
                if part_index == 1 and (
                    _looks_like_title(parts[0].text.strip())
                    or CLAUSE_HEADING.match(parts[0].text.strip())
                ):
                    continue
                if part.end_char - cuts[-1] > SECTION_TARGET_CHARACTERS:
                    cuts.append(part.start_char)
        cuts.append(len(section))
        for part_index, (left, right) in enumerate(pairwise(cuts)):
            clauses.append(
                SplitClause(
                    position=len(clauses) + 1,
                    heading=heading.title if part_index == 0 else None,
                    text=section[left:right],
                    start_char=start + left,
                    end_char=start + right,
                )
            )
    return clauses
