"""Fetch the Indiana Code as official HTML and parse it into one record per section.

Source: the Indiana General Assembly publishes the whole Code once a year as one zip,
    https://iga.in.gov/ic/{year}/{year}-Indiana-Code-html.zip
holding one HTML file per title (2026-Indiana-Code-html/2026_Indiana_Code_HTML/32.html) and a few
PDFs. For a file it does not have, and for a client whose User-Agent it does not accept, the
server answers HTTP 200 with a small JavaScript page, so a download is checked to be the zip.

The files are exported from WordPerfect. Three quirks shape the parser:
- The HTML is flat. Each title, article, chapter and section header is a <div> directly under
  <body> that holds only a number and a heading; a section's text is the run of paragraphs after
  its header, up to the next header.
- Nesting is only visual: a paragraph's level, (a), (1), (A) or (i), shows as its margin-left.
- A section whose text changes on a known date is published once per version, as consecutive
  headers with the same number, each opening with an italic note that says when it is in force
  ("Note: This version of section effective until 7-1-2026. ..."). Chapters and articles carry
  such notes too. Which text is law therefore depends on a date, which callers pass as `as_of`.
"""

import logging
import re
import zipfile
from collections import Counter
from collections.abc import Collection, Iterator
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path, PurePosixPath

from bs4 import BeautifulSoup, SoupStrainer, Tag

from app.ingestion.statutes.download import USER_AGENT, download_checked
from app.ingestion.statutes.records import (
    EXPIRED_VERSION,
    FUTURE_VERSION,
    MALFORMED,
    NON_OPERATIVE,
    TABLE_CELL_SEPARATOR,
    StatuteSection,
    Unit,
    normalise,
)

log = logging.getLogger(__name__)

# --- Where the data comes from -------------------------------------------------------------------

INDIANA_ZIP_URL_TEMPLATE = "https://iga.in.gov/ic/{year}/{year}-Indiana-Code-html.zip"
DATA_DIR = Path(__file__).resolve().parents[3] / "data" / "statutes" / "indiana"
# The 2026 zip is 43.5 MB. In place of a file it does not have, or of any file for a client whose
# User-Agent it rejects (the defaults of curl and python-requests), the server sends its 691-byte
# app shell with status 200, so a smaller download is not the Code.
MIN_ZIP_BYTES = 10_000_000
# The name of a title file in the zip, e.g. 2026-Indiana-Code-html/2026_Indiana_Code_HTML/32.html.
# It is not always the title number: 7.html holds Title 7.1.
TITLE_FILE_NAME = re.compile(r"(\d+)\.html")
SOURCE_URL_TEMPLATE = "https://iga.in.gov/laws/{year}/ic/titles/{code_title}#{external_id}"
# The API contract's code for Indiana sources; stored as written in statute_chunks.jurisdiction.
JURISDICTION = "US-IN"

# --- Headers -------------------------------------------------------------------------------------

# The class of each kind of header div, outermost first. A header holds only a number span
# ("IC 32-31-3") and a heading span ("Chapter 3. Security Deposits").
TITLE, ARTICLE, CHAPTER, SECTION = "title", "article", "chapter", "section"
HEADER_CLASSES = (TITLE, ARTICLE, CHAPTER, SECTION)
NUMBER_SPAN_ID = "ic_number"
HEADING_SPAN_ID = "shortdescription"
NUMBER_PREFIX = "IC "
# A title's heading repeats its number: "TITLE 32. PROPERTY".
TITLE_HEADING_PREFIX = re.compile(r"TITLE [\d.]+\.\s*")
# Versions after the first of a section, chapter or article have a letter suffix on their id but
# not on their number: id "24-5-0.5-3-b", number "IC 24-5-0.5-3".
VERSIONED_ID = re.compile(r"(?P<number>.+)-[a-z]")
# The headings of the stubs left where a section was repealed or has expired, compared without
# trailing punctuation. Only a whole heading counts: IC 1-1-5-6 "Expired statutes" is law.
STUB_HEADINGS = frozenset({"repealed", "expired"})

# --- Paragraphs after a header -------------------------------------------------------------------

# Recodification tables after headers, and "[Pre-2002 Recodification Citation: ...]" lines in
# sections. They cite older law and are never part of the text.
DERIVATION_CLASS = "derivation"
# The italic line after a section's text that lists the laws that enacted and amended it: "As added
# by P.L.2-2002, SEC.16.", "Formerly: Acts 1971, P.L.367, SEC.1. As amended by ...". A few stubs
# have "As added P.L.2-2008, SEC.6. Repealed by ..." or "Repealed, as added by ...".
HISTORY_PREFIXES = ("As added", "As amended by", "Formerly", "Amended by", "Repealed", "Expired")
# Italic notes above a section's text. A version note says when this version is in force; a
# revisor's note explains an editorial decision. Both go into the record's history, not its text.
VERSION_NOTE_PREFIX = "Note:"
NOTE_PREFIXES = (VERSION_NOTE_PREFIX, "Revisor's Note:")
# A centered italic line above a section, chapter or article that takes effect later, read like a
# version note: "Effective 7-1-2027." (66 sections, 10 chapters and 2 articles in 2026).
EFFECTIVE_LINE = re.compile(r"Effective \d{1,2}-\d{1,2}-\d{4}\.")

# --- Version notes -------------------------------------------------------------------------------

# A note describes its own version, then its neighbours after "See also": "Note: This version of
# section effective until 7-1-2026. See also following version of this section, effective 7-1-2026."
SEE_ALSO = "See also"
NOTE_DATE = r"(\d{1,2})-(\d{1,2})-(\d{4})"  # month-day-year
EFFECTIVE_UNTIL = re.compile(rf"effective until {NOTE_DATE}", re.IGNORECASE)
EFFECTIVE_FROM = re.compile(rf"effective {NOTE_DATE}", re.IGNORECASE)
# A version that is a repeal, "This repeal of section effective 7-1-2027.", or that has been
# repealed, "This version of chapter repealed by P.L.145-2026, SEC.62.", is not law.
REPEAL = re.compile(r"\brepeal", re.IGNORECASE)
# Each neighbour named after "See also" starts with one of these words: "following version",
# "preceding repeal", and once (IC 36-7-15.1-26-b) "previous version".
NEIGHBOUR = re.compile(r"\b(following|preceding|previous)\b")
FOLLOWING = "following"

# --- Section text --------------------------------------------------------------------------------

# The first paragraph of a section starts with its number: "Sec. 12. (a) Upon termination ...".
SECTION_MARKER = re.compile(r"Sec\.\s*[\w.\-]+\.\s*")
# The number that opens a numbered paragraph: (a), (1), (A), (i), (aa), (II), (3.1), (33a). Words
# in parentheses that open lines of forms, such as "(Signature)" or "(Date)", are not numbers.
PARAGRAPH_NUMBER = re.compile(r"\((?:\d+(?:\.\d+)?[a-z]?|[a-zA-Z]|([a-zA-Z])\1|[ivx]+|[IVX]+)\)")
MARGIN_LEFT = re.compile(r"margin-left:\s*([\d.]+)in")
# The indents, in inches, of the standard levels (a), (1), (A) and (i). A few sections use other
# scales: the levels of IC 6-1.1-24-6.8 are 0.2475in, 0.3725in and 0.4975in, those of
# IC 6-1.1-10-47 are 0.31in, 0.4975in and 0.6225in. As 0.4975in is (i) in one and (A) in the other,
# no indent-to-level table fits both; a paragraph's level is the rank of its indent in its section.
STANDARD_INDENTS = frozenset({0.0, 0.31, 0.4375, 0.561667})
# WordPerfect indents editorial lines (derivation lines, blank spacers) 0.185in. On the 20 lines of
# law that have it, in five sections such as subsection (b) of IC 27-8-13-8, it is not a level.
EDITORIAL_INDENT = 0.185


@dataclass(frozen=True)
class VersionWindow:
    """When a version of a section, chapter or article is law, as its note states.

    start: first day in force; None when the note names none.
    end: first day no longer in force; None when the note names none.
    repealed: the version is a repeal, or was repealed; it is never law.
    """

    start: date | None = None
    end: date | None = None
    repealed: bool = False


# The window of a section, chapter or article without a version note.
ALWAYS_IN_FORCE = VersionWindow()


@dataclass
class Block:
    """A header and the elements after it, up to the next header."""

    kind: str  # one of HEADER_CLASSES
    header: Tag
    elements: list[Tag] = field(default_factory=list)


@dataclass
class BlockContents:
    """The elements after a header, sorted by what they are."""

    text: list[Tag] = field(default_factory=list)  # paragraphs and table wrappers of law text
    notes: list[str] = field(default_factory=list)  # version and revisor's notes, in order
    history: str = ""  # the line listing the laws that enacted and amended the section


@dataclass(frozen=True)
class Enclosing:
    """The title a section is in, and the windows of its article and chapter."""

    title_number: str  # "32", "7.1"
    title_name: str  # "PROPERTY"
    article_window: VersionWindow = ALWAYS_IN_FORCE
    chapter_window: VersionWindow = ALWAYS_IN_FORCE


# --- Download ------------------------------------------------------------------------------------


def code_zip_url(year: int) -> str:
    """URL of the zip of the whole Code as published in `year`."""
    return INDIANA_ZIP_URL_TEMPLATE.format(year=year)


def download_code(year: int, data_dir: Path = DATA_DIR, fresh: bool = False) -> Path:
    """Download the Code's zip to data_dir/{year}-Indiana-Code-html.zip and return its path.

    A valid zip already there is reused, so a run makes at most one request. With fresh=True it
    is downloaded again, as the refresh does: it needs the zip the site serves today, which a
    copy saved earlier may not be. The copy already there is kept if the new download is not
    the Code.
    """
    target = data_dir / f"{year}-Indiana-Code-html.zip"
    expected = (
        "the Indiana Code zip. For a file it does not have, and for a client whose User-Agent it "
        f"rejects, the server sends a small JavaScript page with status 200; this request's "
        f"User-Agent was {USER_AGENT!r}"
    )
    return download_checked(code_zip_url(year), target, is_code_zip, expected, reuse=not fresh)


def is_code_zip(path: Path) -> bool:
    """True for a zip file big enough to be the Code rather than the server's app shell."""
    return path.is_file() and path.stat().st_size >= MIN_ZIP_BYTES and zipfile.is_zipfile(path)


# --- Titles and headers --------------------------------------------------------------------------


def parse_code_zip(
    zip_path: Path,
    year: int,
    as_of: date,
    skipped: Counter[str],
    titles: list[str] | None = None,
) -> Iterator[StatuteSection]:
    """Yield the sections of a downloaded Code zip that are law on `as_of`; see parse_title_html.

    Title files are read in title order. `titles`, e.g. ["32", "7.1"], limits the result to those
    titles, matched against the number on each title header, since file names are not title
    numbers.
    """
    with zipfile.ZipFile(zip_path) as archive:
        names = title_file_names(archive)
        if not names:
            raise ValueError(f"{zip_path} holds no title files (expected e.g. .../32.html)")
        for name in names:
            log.info("Parsing %s", name)
            yield from parse_title_html(archive.read(name), year, as_of, skipped, titles)


def title_file_names(archive: zipfile.ZipFile) -> list[str]:
    """The names of the zip's title files, 1.html to 37.html, in title order."""
    numbered: list[tuple[int, str]] = []
    for name in archive.namelist():
        match = TITLE_FILE_NAME.fullmatch(PurePosixPath(name).name)
        if match is not None:
            numbered.append((int(match.group(1)), name))
    return [name for _, name in sorted(numbered)]


def code_titles(zip_path: Path) -> list[str]:
    """The number of every title in a downloaded Code zip, in file order, e.g. '1', '2', '7.1'.

    These are the numbers that parse_code_zip matches its `titles` against, so a caller can check
    a request before parsing. Only the title headers are parsed, which takes a few seconds for
    the whole Code; parsing every file in full takes about eleven.
    """
    title_headers = SoupStrainer("div", class_=TITLE)
    numbers: list[str] = []
    with zipfile.ZipFile(zip_path) as archive:
        for name in title_file_names(archive):
            soup = BeautifulSoup(archive.read(name), "lxml", parse_only=title_headers)
            numbers.extend(header_number(header) for header in soup.find_all(title_headers))
    return numbers


def parse_title_html(
    html: bytes,
    year: int,
    as_of: date,
    skipped: Counter[str],
    titles: Collection[str] | None = None,
) -> Iterator[StatuteSection]:
    """Yield one StatuteSection per section of an Indiana Code title file that is law on `as_of`.

    Sections that are not yielded are counted in `skipped`: "non_operative" for repeal and expiry
    stubs, "future_version" and "expired_version" for versions not in force on as_of, and
    "malformed". `titles`, if given, limits the parse to the titles with those numbers.
    """
    soup = BeautifulSoup(html, "lxml")
    if soup.body is None:
        raise ValueError("Not an Indiana Code title file: the document has no <body>")
    log_unusual_indents(soup.body)
    # The versions of a section are consecutive headers with the same number. They are collected
    # before any is yielded, because a later version can replace an earlier one.
    versions: list[StatuteSection] = []
    number: str | None = None
    for block, enclosing in section_blocks(soup.body, titles):
        if header_number(block.header) != number:
            yield from latest_versions(versions, skipped)
            versions, number = [], header_number(block.header)
        record = read_section(block, enclosing, year, as_of, skipped)
        if record is not None:
            versions.append(record)
    yield from latest_versions(versions, skipped)


def section_blocks(body: Tag, titles: Collection[str] | None) -> Iterator[tuple[Block, Enclosing]]:
    """Each section block of the wanted titles, with the title, article and chapter it is in."""
    enclosing: Enclosing | None = None
    for block in header_blocks(body):
        if block.kind == TITLE:
            enclosing = read_title(block)
        elif enclosing is None:
            raise ValueError(f"Header {block.header.get('id')!r} comes before any title header")
        elif titles is not None and enclosing.title_number not in titles:
            continue
        elif block.kind == ARTICLE:
            window = header_window(block)
            enclosing = replace(enclosing, article_window=window, chapter_window=ALWAYS_IN_FORCE)
        elif block.kind == CHAPTER:
            enclosing = replace(enclosing, chapter_window=header_window(block))
        else:
            yield block, enclosing
    if enclosing is None:
        raise ValueError("Not an Indiana Code title file: it has no title header (div.title)")


def header_blocks(body: Tag) -> Iterator[Block]:
    """Split the flat <body> into blocks, each a header and the elements after it."""
    block: Block | None = None
    for element in body.children:
        # WordPerfect writes only elements directly in <body>, the title header first. A string
        # there can only be whitespace between elements, not text of the Code.
        if not isinstance(element, Tag):
            continue
        kind = header_kind(element)
        if kind is not None:
            if block is not None:
                yield block
            block = Block(kind=kind, header=element)
        elif block is not None:
            block.elements.append(element)
    if block is not None:
        yield block


def header_kind(element: Tag) -> str | None:
    """'title', 'article', 'chapter' or 'section' for a header div; None for any other element."""
    if element.name != "div":
        return None
    classes = element.get("class") or []
    return next((kind for kind in HEADER_CLASSES if kind in classes), None)


def read_title(block: Block) -> Enclosing:
    """The title that a title header opens, with no article or chapter yet."""
    heading = span_text(block.header, HEADING_SPAN_ID)
    prefix = TITLE_HEADING_PREFIX.match(heading)
    name = heading[prefix.end() :] if prefix is not None else heading
    return Enclosing(title_number=header_number(block.header), title_name=name)


def header_window(block: Block) -> VersionWindow:
    """The window that the version note after a chapter or article header states."""
    return version_window(read_contents(block.elements))


def header_number(header: Tag) -> str:
    """The number on a header without its "IC " prefix, e.g. '32-31-3-12'; '' if it has none."""
    return span_text(header, NUMBER_SPAN_ID).removeprefix(NUMBER_PREFIX)


def span_text(header: Tag, span_id: str) -> str:
    """The normalised text of the header's span with this id, or '' if it has none."""
    span = header.find("span", id=span_id)
    return normalise(span.get_text()) if span is not None else ""


def log_unusual_indents(body: Tag) -> None:
    """Log at DEBUG, once per title file, each paragraph indent that is not a standard level."""
    if not log.isEnabledFor(logging.DEBUG):
        return  # the scan over every paragraph is only worth it when the lines are shown
    title = body.find("div", class_=TITLE)
    title_number = header_number(title) if isinstance(title, Tag) else "?"
    indents = {indent(paragraph) for paragraph in body.find_all("p", recursive=False)}
    for inches in sorted(indents - STANDARD_INDENTS):
        log.debug("Title %s: paragraphs indented %gin, a non-standard level", title_number, inches)


# --- Sections ------------------------------------------------------------------------------------


def read_section(
    block: Block, enclosing: Enclosing, year: int, as_of: date, skipped: Counter[str]
) -> StatuteSection | None:
    """The record for one section version that is law on `as_of`, or None (counted in skipped)."""
    external_id = str(block.header.get("id") or "")
    if not external_id:
        reject_malformed(block, "no id", skipped)
        return None
    contents = read_contents(block.elements)
    window = version_window(contents)
    heading = span_text(block.header, HEADING_SPAN_ID)
    reason = skip_reason(heading, window, enclosing, as_of)
    if reason is not None:
        skipped[reason] += 1
        return None
    units = collect_units(contents.text)
    if not units:
        reject_malformed(block, "empty body", skipped)
        return None
    number = section_number(external_id, header_number(block.header))
    return StatuteSection(
        jurisdiction=JURISDICTION,
        external_id=external_id,
        code_title=enclosing.title_number,
        title_name=enclosing.title_name,
        section=number,
        citation=f"Ind. Code § {number}",
        heading=heading,
        units=units,
        history=" ".join(part for part in [contents.history, *contents.notes] if part),
        effective_date=window.start,
        source_url=SOURCE_URL_TEMPLATE.format(
            year=year, code_title=enclosing.title_number, external_id=external_id
        ),
    )


def reject_malformed(block: Block, reason: str, skipped: Counter[str]) -> None:
    """Count a section that cannot become a record, and log which one and why."""
    skipped[MALFORMED] += 1
    label = block.header.get("id") or f"<no id> ({span_text(block.header, NUMBER_SPAN_ID)})"
    log.warning("Skipping section %s: %s", label, reason)


def skip_reason(
    heading: str, window: VersionWindow, enclosing: Enclosing, as_of: date
) -> str | None:
    """Why a section version is not law on `as_of`, as a `skipped` key; None if it is law.

    A version is law only if its own window, its chapter's and its article's all contain as_of.
    """
    if is_stub_heading(heading) or window.repealed:
        return NON_OPERATIVE
    for layer_window in (window, enclosing.chapter_window, enclosing.article_window):
        if not is_in_force(layer_window, as_of):
            starts_later = layer_window.start is not None and as_of < layer_window.start
            return FUTURE_VERSION if starts_later else EXPIRED_VERSION
    return None


def is_stub_heading(heading: str) -> bool:
    """True for the headings "Repealed" and "Expired" of stubs; "Expired statutes" is law."""
    return heading.rstrip(".,;: ").lower() in STUB_HEADINGS


def section_number(external_id: str, number: str) -> str:
    """The id without a version suffix, '24-5-0.5-3-b' -> '24-5-0.5-3', when the header's number
    confirms it; otherwise the id, so that a section number is never cut short."""
    match = VERSIONED_ID.fullmatch(external_id)
    if match is not None and match["number"] == number:
        return match["number"]
    return external_id


def latest_versions(versions: list[StatuteSection], skipped: Counter[str]) -> list[StatuteSection]:
    """Which of the in-force versions of one section number to yield.

    When more than one names its start date, only the one that started last is law, and the
    others are counted as expired; a note does not always name the end of its version. Versions
    without a start date are all kept: IC 12-7-2.1-127 has two, "Division" and "Drug", because two
    definitions were given the same number.
    """
    starts = [version.effective_date for version in versions if version.effective_date]
    latest = max(starts, default=None)
    kept = [
        version
        for version in versions
        if version.effective_date is None or version.effective_date == latest
    ]
    if len(kept) < len(versions):
        skipped[EXPIRED_VERSION] += len(versions) - len(kept)
    return kept


# --- Paragraphs, notes and history ---------------------------------------------------------------


def read_contents(elements: list[Tag]) -> BlockContents:
    """Sort the elements after a header into law text, notes and the history line."""
    contents = BlockContents()
    for element in elements:
        if DERIVATION_CLASS in (element.get("class") or []):
            continue
        if element.name == "p":
            add_paragraph(contents, element)
        elif element.name == "table" or element.find("table") is not None:
            contents.text.append(element)
        # Anything else is layout: the tables of contents after title, article and chapter
        # headers, and the picture of the state seal in IC 2-6-2-2.
    return contents


def add_paragraph(contents: BlockContents, paragraph: Tag) -> None:
    """File one <p> as law text, a note, or the history line; drop it if it is blank."""
    text = normalise(paragraph.get_text())
    if not text:
        return  # a spacer line
    if text.startswith(HISTORY_PREFIXES) and is_italic(paragraph):
        contents.history = text  # the last such line is the history line
    elif is_note(text) and is_italic(paragraph):
        contents.notes.append(text)
    else:
        contents.text.append(paragraph)


def is_note(text: str) -> bool:
    """True for a version note, a revisor's note, or an "Effective 7-1-2027." line."""
    return text.startswith(NOTE_PREFIXES) or EFFECTIVE_LINE.fullmatch(text) is not None


def is_italic(paragraph: Tag) -> bool:
    """True if all of a paragraph's text is inside <i> elements, as for notes and history lines.

    A body paragraph that happens to start with "Note:" is not italic (IC 35-33-1-6).
    """
    italic_text = "".join(element.get_text() for element in paragraph.find_all("i"))
    return normalise(italic_text) == normalise(paragraph.get_text())


# --- Version windows -----------------------------------------------------------------------------


def version_window(contents: BlockContents) -> VersionWindow:
    """The window that the first version note after a header states; ALWAYS_IN_FORCE if none.

    Revisor's notes state no window, even those about effective dates.
    """
    for note in contents.notes:
        if note.startswith(VERSION_NOTE_PREFIX) or EFFECTIVE_LINE.fullmatch(note):
            return parse_version_note(note)
    return ALWAYS_IN_FORCE


def parse_version_note(note: str) -> VersionWindow:
    """The window that a version note, or an "Effective 7-1-2027." line, states.

    The part before "See also" is about this version: "effective until D" ends it, otherwise
    "effective D" starts it, and a repeal is never law. The neighbours named after it can fill in
    a date left open: a following version that is effective D ends this one on D, and a preceding
    version in force until D means that this one starts on D. A note without dates, such as
    "This version of section added by P.L.145-2026, SEC.63.", leaves both open.
    """
    own, _, neighbours = note.partition(SEE_ALSO)
    end = note_date(EFFECTIVE_UNTIL, own)
    start = None if end is not None else note_date(EFFECTIVE_FROM, own)
    for direction, clause in neighbour_clauses(neighbours):
        if direction == FOLLOWING and end is None:
            end = note_date(EFFECTIVE_FROM, clause)
        elif direction != FOLLOWING and start is None:
            start = note_date(EFFECTIVE_UNTIL, clause)
    return VersionWindow(start=start, end=end, repealed=REPEAL.search(own) is not None)


def neighbour_clauses(neighbours: str) -> list[tuple[str, str]]:
    """The "See also" part of a note, one (direction, clause) pair per neighbour it names, e.g.
    ("following", " version of this section, effective 7-1-2026.")."""
    pieces = NEIGHBOUR.split(neighbours)  # [text before, word, clause, word, clause, ...]
    return list(zip(pieces[1::2], pieces[2::2], strict=True))


def note_date(pattern: re.Pattern[str], text: str) -> date | None:
    """The month-day-year date in the first match of `pattern` in `text`, or None."""
    match = pattern.search(text)
    if match is None:
        return None
    month, day, year = (int(group) for group in match.groups())
    return date(year, month, day)


def is_in_force(window: VersionWindow, as_of: date) -> bool:
    """True if a version with this window is law on `as_of`."""
    if window.repealed:
        return False
    started = window.start is None or window.start <= as_of
    ended = window.end is not None and window.end <= as_of
    return started and not ended


# --- Units ---------------------------------------------------------------------------------------


def collect_units(text: list[Tag]) -> list[Unit]:
    """Split a section's text into Units, in reading order.

    A paragraph that starts with a number, such as (a) or (1), is a unit nested in the nearest less
    indented numbered paragraph above it: label "(a)(1)", lead-in the texts of the units it is
    nested in. A paragraph without a number continues the numbered unit at its indent, as "all as
    itemized by the landlord ..." closes (a) after (a)(3). Unnumbered text before the first number
    is the section's chapeau: an unlabelled unit whose text starts the lead-in of every unit after
    it. Each table row is a unit of the paragraph above the table.
    """
    units: list[Unit] = []
    chapeau: list[str] = []
    open_units: dict[int, Unit] = {}  # level -> the numbered unit that the lines below it are in
    levels = indent_levels(text)
    level = 0  # of the last paragraph; a table belongs to it
    seen_number = False
    for element in text:
        if element.name != "p":
            for row in table_rows(element):
                units.append(continuation(row, level, open_units, chapeau))
            continue
        level = levels[indent(element)]
        line = normalise(element.get_text())
        if element is text[0]:
            line = strip_section_marker(line)
        if not line:
            continue  # a first paragraph that held only "Sec. 5."
        # A line at this level closes every numbered unit nested deeper than it.
        open_units = {lvl: open_unit for lvl, open_unit in open_units.items() if lvl <= level}
        number = PARAGRAPH_NUMBER.match(line)
        if number is not None:
            unit = numbered_unit(line, number.group(), level, open_units, chapeau)
            open_units[level] = unit
            seen_number = True
        elif not seen_number and level == 0:
            unit = Unit(label="", text=line, lead_in="")
            chapeau.append(line)
        else:
            unit = continuation(line, level, open_units, chapeau)
        units.append(unit)
    return units


def strip_section_marker(line: str) -> str:
    """'Sec. 12. (a) Upon termination ...' -> '(a) Upon termination ...'."""
    marker = SECTION_MARKER.match(line)
    return line[marker.end() :] if marker is not None else line


def numbered_unit(
    text: str, number: str, level: int, open_units: dict[int, Unit], chapeau: list[str]
) -> Unit:
    """The unit of a numbered paragraph, nested in the open numbered units at lower levels."""
    parents = open_units_up_to(open_units, level - 1)
    label = (parents[-1].label if parents else "") + number
    lead_in = " ".join([*chapeau, *(parent.text for parent in parents)])
    return Unit(label=label, text=text, lead_in=lead_in)


def continuation(text: str, level: int, open_units: dict[int, Unit], chapeau: list[str]) -> Unit:
    """The unit of an unnumbered line: part of the open numbered unit at its level or the nearest
    one above, whose label it takes and whose text, after its parents' texts, is its lead-in."""
    owners = open_units_up_to(open_units, level)
    label = owners[-1].label if owners else ""
    lead_in = " ".join([*chapeau, *(owner.text for owner in owners)])
    return Unit(label=label, text=text, lead_in=lead_in)


def open_units_up_to(open_units: dict[int, Unit], level: int) -> list[Unit]:
    """The open numbered units at levels up to `level`, outermost first."""
    return [open_units[lvl] for lvl in sorted(open_units) if lvl <= level]


def indent(paragraph: Tag) -> float:
    """A paragraph's margin-left in inches; 0 for none, and for the editorial indent."""
    match = MARGIN_LEFT.search(str(paragraph.get("style") or ""))
    inches = float(match.group(1)) if match is not None else 0.0
    return 0.0 if inches <= EDITORIAL_INDENT else inches


def indent_levels(text: list[Tag]) -> dict[float, int]:
    """Each paragraph indent in a section's text mapped to its level, 0 for the least indented."""
    indents = sorted({indent(element) for element in text if element.name == "p"})
    return {inches: level for level, inches in enumerate(indents)}


def table_rows(wrapper: Tag) -> list[str]:
    """The rows of the table in `wrapper`, each its cells' text joined by " | ".

    A row whose cells are all blank is left out. Blank cells in other rows keep their place, so
    that a row's columns still line up with the header row's.
    """
    rows: list[str] = []
    for row in wrapper.find_all("tr"):
        cells = [cell_text(cell) for cell in row.find_all(["td", "th"], recursive=False)]
        if any(cells):
            rows.append(normalise(TABLE_CELL_SEPARATOR.join(cells)))
    return rows


def cell_text(cell: Tag) -> str:
    """A table cell's text. The paragraphs of a cell ("Participant's Years", "of Service") are
    joined with a space; inline markup inside one paragraph adds none."""
    paragraphs = cell.find_all("p") or [cell]
    return normalise(" ".join(paragraph.get_text() for paragraph in paragraphs))
