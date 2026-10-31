"""PDF source geometry, conservative heading hierarchy, and lossless reading blocks."""

import re
from collections import Counter, defaultdict
from io import BytesIO
from statistics import median
from typing import Literal

import pdfplumber
from pydantic import BaseModel, ConfigDict, Field

from app.services.clause_splitting import (
    CLAUSE_HEADING,
    SplitClause,
    _looks_like_title,
    split_paragraphs,
)


class LayoutLine(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    page: int = Field(ge=1)
    x0: float
    top: float
    x1: float
    bottom: float
    page_width: float = Field(gt=0)
    page_height: float = Field(gt=0)
    size: float = Field(gt=0)
    bold: bool


class DocumentLayout(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal["pdf_geometry_v1"] = "pdf_geometry_v1"
    lines: list[LayoutLine] = Field(max_length=100_000)


class ExtractedDocument(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str
    layout: DocumentLayout | None = None


def extract_pdf_layout(content: bytes) -> ExtractedDocument:
    """Construct one canonical string and source ranges in the same pass."""
    chunks: list[str] = []
    lines: list[LayoutLine] = []
    offset = 0
    with pdfplumber.open(BytesIO(content)) as pdf:
        for number, page in enumerate(pdf.pages, 1):
            previous_bottom = None
            previous_size = 0.0
            for line in page.extract_text_lines(return_chars=True):
                value = line["text"].replace("\r", "")
                if not value.strip():
                    continue
                chars = [c for c in line["chars"] if c.get("text", "").strip()]
                sizes = [float(c["size"]) for c in chars if float(c["size"]) > 0]
                if not sizes:
                    continue
                size = median(sizes)
                gap = line["top"] - previous_bottom if previous_bottom is not None else 0
                separator = (
                    "\n\n"
                    if previous_bottom is None or gap > max(size, previous_size) * 0.5
                    else "\n"
                )
                if chunks:
                    chunks.append(separator)
                    offset += len(separator)
                bold = (
                    sum(
                        bool(
                            re.search(
                                r"bold|black|heavy|demi", c.get("fontname", ""), re.IGNORECASE
                            )
                        )
                        for c in chars
                    )
                    > len(chars) * 0.6
                )
                lines.append(
                    LayoutLine(
                        start=offset,
                        end=offset + len(value),
                        page=number,
                        x0=line["x0"],
                        x1=line["x1"],
                        top=line["top"],
                        bottom=line["bottom"],
                        page_width=page.width,
                        page_height=page.height,
                        size=size,
                        bold=bold,
                    )
                )
                chunks.append(value)
                offset += len(value)
                previous_bottom, previous_size = line["bottom"], size
            # Release pdfminer page caches before parsing the next page.
            page.close()
    return ExtractedDocument(text="".join(chunks), layout=DocumentLayout(lines=lines))


def split_layout_clauses(text: str, layout: DocumentLayout) -> list[SplitClause]:
    """Use geometry to label sections; ambiguous content stays unlabeled."""
    lines = layout.lines
    previous_end = 0
    for line in lines:
        if line.start < previous_end or line.end > len(text) or line.end <= line.start:
            raise ValueError("Invalid extraction layout ranges.")
        previous_end = line.end
    if not lines:
        return split_paragraphs(text)
    weights: Counter[float] = Counter()
    repeats: dict[str, set[int]] = defaultdict(set)
    for line in lines:
        value = text[line.start : line.end]
        weights[round(line.size, 1)] += len(value)
        if line.top < line.page_height * 0.12 or line.bottom > line.page_height * 0.88:
            repeats[re.sub(r"\d+", "#", value.strip().lower())].add(line.page)
    body_size = weights.most_common(1)[0][0]
    largest_size = max(line.size for line in lines)
    candidates: list[tuple[LayoutLine, str]] = []
    contents_page = None
    for index, line in enumerate(lines):
        value = text[line.start : line.end].strip()
        normalized = re.sub(r"\d+", "#", value.lower())
        margin = line.top < line.page_height * 0.12 or line.bottom > line.page_height * 0.88
        if margin and len(repeats[normalized]) >= 3:
            continue
        if re.search(r"https?://|www\.|\bpage\s+\d+", value, re.IGNORECASE):
            continue
        if re.fullmatch(r"(?:table of )?contents", value, re.IGNORECASE):
            contents_page = line.page
            continue
        following = " ".join(text[item.start : item.end] for item in lines[index + 1 : index + 4])
        if (
            line.page == 1
            and line.size < largest_size * 0.85
            and re.match(r"(?:Department|University|Institute)\b", following, re.IGNORECASE)
        ):
            # A title-styled byline immediately followed by an affiliation is
            # front matter, not a section heading. Keep its text in the preamble.
            continue
        numbered = bool(CLAUSE_HEADING.match(value))
        if numbered and (line.page == contents_page or re.search(r"\.{2,}\s*\d+$", value)):
            continue
        if len(value) > 160 or len(value.split()) > 18:
            continue
        if not numbered and (
            re.search(r"[.!?;,]$|\b\d{4}\.", value) or not any(c.isalpha() for c in value)
        ):
            continue
        before = lines[index - 1] if index else None
        gap = line.top - before.bottom if before and before.page == line.page else body_size
        title_like = _looks_like_title(value)
        # Same-sized bold prose needs more than capitalization to be a heading.
        if (
            not numbered
            and not title_like
            and (
                len(value.split()) > 10
                or re.search(r"[,;.!?]", value)
                or line.size < body_size * 1.15
            )
        ):
            continue
        larger = line.size >= body_size * 1.15
        strong = line.bold and line.size >= body_size * 0.98
        # A whole line needs typography plus separation, or explicit numbering.
        # Bold words embedded in normal-sized prose are not enough.
        if numbered or (larger and gap > body_size * 0.2) or (strong and gap > body_size * 0.6):
            candidates.append((line, value))
            if not numbered:
                contents_page = None
    if not candidates:
        return split_paragraphs(text)
    sizes = sorted({round(line.size, 1) for line, _ in candidates}, reverse=True)
    stack: list[tuple[int, str]] = []
    sections: list[tuple[int, int, str, tuple[str, ...]]] = []
    for line, title in candidates:
        level = sizes.index(round(line.size, 1)) + 1
        number = re.match(r"\d{1,3}(?:\.\d{1,3})+", title)
        if number:
            level += number.group().count(".")
        while stack and stack[-1][0] >= level:
            stack.pop()
        stack.append((level, title))
        sections.append((line.start, line.end, title, tuple(name for _, name in stack)))
    # If a parent heading has no body before the next heading, keep that parent
    # text with the child, not with the preceding section.
    retained: list[tuple[int, tuple[int, int, str, tuple[str, ...]]]] = []
    group_start = None
    for i, section in enumerate(sections):
        if group_start is None:
            group_start = section[0]
        if i + 1 < len(sections) and not text[section[1] : sections[i + 1][0]].strip():
            continue
        retained.append((group_start, section))
        group_start = None
    result: list[SplitClause] = []
    for i, (start, (_, _, title, path)) in enumerate(retained):
        start = 0 if i == 0 else start
        end = retained[i + 1][0] if i + 1 < len(retained) else len(text)
        segment = text[start:end]
        paragraphs = split_paragraphs(segment)
        cuts = [0]
        for paragraph in paragraphs[1:]:
            if paragraph.end_char - cuts[-1] > 6000 and paragraph.start_char > len(title) + 2:
                cuts.append(paragraph.start_char)
        cuts.append(len(segment))
        for j in range(len(cuts) - 1):
            left, right = start + cuts[j], start + cuts[j + 1]
            result.append(
                SplitClause(
                    position=len(result) + 1,
                    heading=title,
                    text=text[left:right],
                    start_char=left,
                    end_char=right,
                    heading_path=path,
                    section_position=i + 1,
                    is_continuation=j > 0,
                )
            )
    return result
