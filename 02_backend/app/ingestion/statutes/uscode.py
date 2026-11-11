"""Fetch the United States Code as official USLM XML and parse it into one record per section.

Source: the Office of the Law Revision Counsel publishes each title of the Code as a zip holding
one USLM XML file, at
    {base}releasepoints/us/pl/{congress}/{token}/xml_usc{NN}@{congress}-{token}.zip
where base is https://uscode.house.gov/download/. The current release point (congress and token)
is linked from the download page, https://uscode.house.gov/download.html since the site's
"temporary format" (seen 2026-11-11), https://uscode.house.gov/download/download.shtml before.

Two quirks of the format shape the parser:
- Editorial notes quote whole sections of other laws with the same section element the Code
  uses, but without an identifier. Only identified sections outside notes are law.
- Footnotes sit inside the sentence: a marker ref ("1") directly followed by the footnote note.
  Both are dropped and the words around them kept, so "through 1 126" reads "through 126".
  After that first marker, later references to the same footnote are a bare <sup>N</sup>, which
  is blanked too, unless it is the numerator of a fraction such as <sup>1</sup>⁄<sub>12</sub>.
"""

import io
import logging
import re
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import IO

from app.ingestion.runs import MONTH_NAMES

# Used as download.fetch, not imported by name, so that tests can replace download.fetch.
from app.ingestion.statutes import download
from app.ingestion.statutes.records import (
    MALFORMED,
    NON_OPERATIVE,
    TABLE_CELL_SEPARATOR,
    WHITESPACE_RUN,
    StatuteSection,
    Unit,
    normalise,
)

log = logging.getLogger(__name__)

# --- Where the data comes from -------------------------------------------------------------------

USCODE_BASE_URL = "https://uscode.house.gov/download/"
# A Wayback Machine copy of the download area with the same relative paths. Pass it as base_url
# while the official site shows its "Under Maintenance" page.
USCODE_MIRROR_BASE_URL = f"https://web.archive.org/web/20260828id_/{USCODE_BASE_URL}"
# The download page's old name inside the download area; see download_page_urls.
DOWNLOAD_PAGE = "download.shtml"
DATA_DIR = Path(__file__).resolve().parents[3] / "data" / "statutes" / "uscode"
# Title 53 is reserved: it has no sections and no download.
USCODE_TITLES: list[int] = [n for n in range(1, 55) if n != 53]

# The download page links e.g. releasepoints/us/pl/119/102not101/xml_uscAll@119-102not101.zip.
# The token is not always a law number: "102not101" means "through Pub. L. 119-102 except 101".
RELEASE_POINT_LINK = re.compile(r"releasepoints/us/pl/(\d+)/([0-9a-z]+)/xml_uscAll@\1-\2\.zip")
RELEASE_POINT_NAME = re.compile(r"(\d+)-([0-9a-z]+)")
# The law a release point's token names: "102" in "102not101", "138" in "138".
LAW_NUMBER = re.compile(r"\d+")
# How the download page dates a release point, after "Public Law 119-138": "(November 3, 2026)"
# since the site's "temporary format" (2026-11-11), "(07/12/2026)" (month/day/year) before.
# Each follows the law's name directly, so "Public Law 119-13" never reads 119-138's date.
WRITTEN_DATE = r" \(([A-Z][a-z]+) (\d{1,2}), (\d{4})\)"
NUMERIC_DATE = r" \((\d{2})/(\d{2})/(\d{4})\)"

SOURCE_URL_TEMPLATE = (
    "https://uscode.house.gov/view.xhtml"
    "?req=granuleid:USC-prelim-title{title}-section{section}&num=0&edition=prelim"
)
# The API contract's code for federal sources; stored as written in statute_chunks.jurisdiction.
JURISDICTION = "US-FED"

# --- USLM format facts ---------------------------------------------------------------------------

USLM_NAMESPACE = "http://xml.house.gov/schemas/uslm/1.0"
USLM_DOCUMENT_TAG = f"{{{USLM_NAMESPACE}}}uscDoc"
TITLE_IDENTIFIER = re.compile(r"/us/usc/t(\w+)")
# Numbered levels of a section body, outermost first. "level" is USLM's generic level, used
# below subitem (e.g. 42 U.S.C. § 1395i–3(f)(2)(B)(iii)(I)(a)).
STRUCTURAL_TAGS = (
    "subsection",
    "paragraph",
    "subparagraph",
    "clause",
    "subclause",
    "item",
    "subitem",
    "level",
)
# Text printed after (or between) an element's numbered children, such as "unless such Member
# represents such State ..." closing 4 U.S.C. § 113(a). Provisos ("Provided, That ...") sit in
# the same place.
TRAILING_TEXT_TAGS = ("continuation", "proviso")
# A section's own num ("§ 113.") and heading are stored as metadata, not as body text.
SECTION_METADATA_TAGS = ("num", "heading")
# Never body text: footnotes and editorial notes, the enactment credit (kept as history), and
# tables of contents.
SKIP_IN_BODY_TEXT = frozenset({"note", "notes", "sourceCredit", "toc", "layout"})
# The class of the "1" that marks an inline footnote.
FOOTNOTE_MARKER_CLASS = "footnoteRef"
# Fractions are written <sup>1</sup>⁄<sub>12</sub>, with this slash between numerator and
# denominator. A numerator can equal a footnote number of its section (42 U.S.C. § 402).
FRACTION_SLASH = "\u2044"
# A section inside any of these is a quotation, not part of the Code. Notes quote whole sections
# without identifiers: Title 42 has 8,844 section elements, of which 8,465 are real.
QUOTING_ANCESTORS = frozenset({"section", "notes", "quotedContent"})
# Statuses seen on the stubs left by repeal, transfer, etc. Operative sections have no status.
NON_OPERATIVE_STATUSES = frozenset(
    {"repealed", "omitted", "transferred", "renumbered", "reserved", "unknown"}
)
# Hyphenated section numbers use an en dash in the XML ("210–1"); citations and URLs use "-".
EN_DASH = "\u2013"

# --- Text flattening -----------------------------------------------------------------------------

# Blocks that the source sometimes runs together with no whitespace between them, as in
# "Number of Clean-Fuel</p><p>Vehicles" inside one table cell; a space keeps their words apart.
# Inline elements (ref, date, b, i, sup, span, ...) are part of the sentence and get no space.
BLOCK_TAGS = frozenset(
    {"p", "num", "heading", "chapeau", "content", *TRAILING_TEXT_TAGS, *STRUCTURAL_TAGS}
)
TABLE_ROW_TAG = "tr"
TABLE_CELL_TAGS = ("td", "th")
# Adjacent XHTML table cells have no whitespace between them ("0616Width of stripe"), so cells
# are joined with the shared TABLE_CELL_SEPARATOR and rows with this.
TABLE_ROW_SEPARATOR = "\n"
# Newlines and indentation in the source are layout, not content; WHITESPACE_RUN (which also
# matches the narrow no-break space after "§" and the no-break space) collapses them.


@dataclass(frozen=True)
class ReleasePoint:
    """A published snapshot of the Code, named after the last public law it includes."""

    congress: str  # "119"
    token: str  # "102not101"

    @property
    def name(self) -> str:
        """'119-102not101', as used in file names."""
        return f"{self.congress}-{self.token}"

    @property
    def path(self) -> str:
        """'us/pl/119/102not101', as used in download URLs."""
        return f"us/pl/{self.congress}/{self.token}"


def parse_release_point(text: str) -> ReleasePoint:
    """'119-102not101' -> ReleasePoint('119', '102not101')."""
    match = RELEASE_POINT_NAME.fullmatch(text)
    if match is None:
        raise ValueError(f"Not a release point name: {text!r} (expected e.g. '119-102not101')")
    return ReleasePoint(congress=match.group(1), token=match.group(2))


def find_release_point_in_page(html: str) -> ReleasePoint:
    """The release point of the all-titles XML link on the download page."""
    match = RELEASE_POINT_LINK.search(html)
    if match is None:
        raise ValueError(
            "no xml_uscAll release point link found; during maintenance the site serves a page "
            f"without download links (the mirror {USCODE_MIRROR_BASE_URL} can stand in)"
        )
    return ReleasePoint(congress=match.group(1), token=match.group(2))


def download_url(base_url: str, path: str) -> str:
    """`path` under the download area, whether or not `base_url` ends with a slash."""
    return base_url.rstrip("/") + "/" + path


def download_page_urls(base_url: str) -> list[str]:
    """Where the download page has lived, newest first: beside the download area since the site's
    "temporary format" (seen 2026-11-11), inside it before."""
    area = base_url.rstrip("/")
    return [area.rsplit("/", 1)[0] + "/download.html", area + "/" + DOWNLOAD_PAGE]


def release_date_in_page(html: str, release_point: ReleasePoint) -> date | None:
    """The date the download page gives for `release_point`, or None if it gives none.

    The page names the law, not the release point: "Public Law 119-102 (07/12/2026)" for
    119-102not101. Both formats seen are read: "(November 3, 2026)" and "(07/12/2026)".
    """
    number = LAW_NUMBER.match(release_point.token)
    if number is None:
        return None  # a token that does not start with a law's number names no law
    law = f"Public Law {release_point.congress}-{number.group()}"
    written = re.search(re.escape(law) + WRITTEN_DATE, html)
    if written is not None and written.group(1) in MONTH_NAMES:
        month = MONTH_NAMES.index(written.group(1)) + 1
        return checked_date(int(written.group(3)), month, int(written.group(2)))
    numeric = re.search(re.escape(law) + NUMERIC_DATE, html)
    if numeric is not None:
        return checked_date(int(numeric.group(3)), int(numeric.group(1)), int(numeric.group(2)))
    return None


def checked_date(year: int, month: int, day: int) -> date | None:
    """The date, or None for one that does not exist, such as 02/30/2026."""
    try:
        return date(year, month, day)
    except ValueError:
        return None


@dataclass(frozen=True)
class CurrentRelease:
    """What the download page says about the current release point."""

    release_point: ReleasePoint
    released: date | None  # the date the page gives for it; None when it gives none


def discover_release_point(base_url: str = USCODE_BASE_URL) -> ReleasePoint:
    """The release point that the download page currently links to; see discover_release."""
    return discover_release(base_url).release_point


def discover_release(base_url: str = USCODE_BASE_URL) -> CurrentRelease:
    """The release point that the download page currently links to, and its date.

    Both come from one fetch of the page. Each address of download_page_urls is tried in turn.
    When none of them holds a release point link, the ValueError names every address tried and
    why it failed, since the page has moved once already and the reasons tell a moved page from
    a site that is down.
    """
    reasons: list[str] = []
    for page_url in download_page_urls(base_url):
        try:
            return release_at(page_url)
        except (OSError, ValueError) as error:
            reasons.append(f"{page_url}: {error}")
    raise ValueError("No download page holds a release point link. " + " | ".join(reasons))


def release_at(page_url: str) -> CurrentRelease:
    """The release point that the page at `page_url` links to, and its date; OSError or
    ValueError if the page has no release point link."""
    page = io.BytesIO()
    download.fetch(page_url, page)
    html = page.getvalue().decode("utf-8", errors="replace")
    release_point = find_release_point_in_page(html)
    return CurrentRelease(release_point, release_date_in_page(html, release_point))


def title_zip_url(title: int, release_point: ReleasePoint, base_url: str = USCODE_BASE_URL) -> str:
    """URL of one title's XML zip, e.g. .../xml_usc04@119-102not101.zip."""
    file_name = f"xml_usc{title:02d}@{release_point.name}.zip"
    return download_url(base_url, f"releasepoints/{release_point.path}/{file_name}")


def download_title(
    title: int,
    release_point: ReleasePoint,
    base_url: str = USCODE_BASE_URL,
    data_dir: Path = DATA_DIR,
) -> Path:
    """Download one title's zip to data_dir/<release point>/uscNN.zip and return its path.

    A valid zip already on disk is reused, so an interrupted run resumes where it stopped.
    """
    target = data_dir / release_point.name / f"usc{title:02d}.zip"
    url = title_zip_url(title, release_point, base_url)
    # The site answers with an HTML page, not an error status, while under maintenance.
    return download.download_checked(url, target, zipfile.is_zipfile, expected="a zip file")


def parse_title_zip(zip_path: Path, skipped: Counter[str]) -> Iterator[StatuteSection]:
    """Yield the operative sections of a downloaded title zip; see parse_uslm."""
    with zipfile.ZipFile(zip_path) as archive:
        xml_files = [name for name in archive.namelist() if name.endswith(".xml")]
        if len(xml_files) != 1:
            raise ValueError(f"{zip_path} should hold exactly one .xml file, found {xml_files}")
        with archive.open(xml_files[0]) as xml:
            yield from parse_uslm(xml, skipped)


def parse_uslm(xml: IO[bytes], skipped: Counter[str]) -> Iterator[StatuteSection]:
    """Yield one StatuteSection per operative section of a USLM document, in document order.

    Non-operative stubs (repealed, transferred, ...) and malformed sections are not yielded;
    they are counted in `skipped` under "non_operative" and "malformed".
    """
    open_tags: list[str] = []  # local names of the elements enclosing the current one
    code_title = title_name = ""
    for event, element in ET.iterparse(xml, events=("start", "end")):
        if event == "start":
            if not open_tags and element.tag != USLM_DOCUMENT_TAG:
                raise ValueError(f"Not a USLM document: the root element is {element.tag}")
            tag = local_name(element.tag)
            # Only the title directly under main is the Code title; notes quote Acts that
            # have titles of their own ("title i—hemophilia relief fund" in Title 42).
            if tag == "title" and open_tags[-1:] == ["main"]:
                code_title = title_number(element.get("identifier", ""))
            open_tags.append(tag)
            continue
        # Text and children are complete only at an element's end event.
        tag = open_tags.pop()
        if tag == "docPublicationName":
            log.info("Parsing USLM document %s", element.text)
        elif tag == "heading" and open_tags[-2:] == ["main", "title"]:
            title_name = flatten_text(element)
        elif tag == "section" and not QUOTING_ANCESTORS.intersection(open_tags):
            if not code_title:
                raise ValueError(f"Section {element.get('identifier')} is outside a Code title")
            record = read_section(element, code_title, title_name, skipped)
            if record is not None:
                yield record
        if "section" not in open_tags:
            # Nothing outside a section is needed once it ends; Title 42 alone is 113 MB.
            element.clear()


def read_section(
    section: ET.Element, code_title: str, title_name: str, skipped: Counter[str]
) -> StatuteSection | None:
    """The record for one top-level section, or None (counted in `skipped`) if it is not law."""
    if is_non_operative(section):
        skipped[NON_OPERATIVE] += 1
        return None
    identifier = section.get("identifier", "")
    blank_repeated_footnote_markers(section)
    units = collect_units(section)
    problem = malformed_reason(identifier, units)
    if problem is not None:
        skipped[MALFORMED] += 1
        log.warning("Skipping section %s: %s", identifier or "<no identifier>", problem)
        return None
    number = section_number(identifier)
    return StatuteSection(
        jurisdiction=JURISDICTION,
        external_id=identifier,
        code_title=code_title,
        title_name=title_name,
        section=number,
        citation=f"{code_title} U.S.C. § {number}",
        heading=child_text(section, "heading"),
        units=units,
        history=child_text(section, "sourceCredit"),
        effective_date=None,  # the Code gives no per-section effective date
        source_url=SOURCE_URL_TEMPLATE.format(title=code_title, section=number),
    )


def is_non_operative(section: ET.Element) -> bool:
    """True for a stub left by repeal, transfer, omission, etc.; these carry a status."""
    status = section.get("status")
    if status is not None and status not in NON_OPERATIVE_STATUSES:
        log.warning(
            "Section %s has unrecognised status %r; skipping it as non-operative",
            section.get("identifier") or "<no identifier>",
            status,
        )
    return status is not None


def malformed_reason(identifier: str, units: list[Unit]) -> str | None:
    """Why an operative-looking section cannot become a record, or None if it can."""
    if not identifier:
        return "no identifier"
    # Combined stubs list several sections ("/us/usc/t42/s3 /us/usc/t42/s4") or a range
    # ("/us/usc/t42/s1...1j"); they normally carry a status and never reach this check.
    if " " in identifier:
        return "identifier lists several sections"
    if "..." in identifier:
        return "identifier is a range of sections"
    if not units:
        return "empty body"
    return None


def title_number(identifier: str) -> str:
    """'/us/usc/t4' -> '4'."""
    match = TITLE_IDENTIFIER.fullmatch(identifier)
    if match is None:
        raise ValueError(f"Unexpected title identifier {identifier!r} (expected e.g. '/us/usc/t4')")
    return match.group(1)


def section_number(identifier: str) -> str:
    """'/us/usc/t42/s210–1' -> '210-1': the last path part without its "s", en dash as hyphen."""
    return identifier.rsplit("/", 1)[-1].removeprefix("s").replace(EN_DASH, "-")


def blank_repeated_footnote_markers(section: ET.Element) -> None:
    """Blank each bare <sup>N</sup> that repeats the marker of one of the section's footnotes.

    Only the first reference to a footnote is a footnoteRef; later references to it are plain
    <sup>N</sup>, as in 4 U.S.C. § 116(b): "through <sup>1</sup> 126". A sup whose text is not a
    footnote number, or that is the numerator of a fraction, is a real superscript and stays.
    """
    # {*} matches any namespace: a sup inside an XHTML table is an XHTML element.
    footnote_numbers = {
        child_text(note, "num") for note in section.iterfind(".//{*}note[@type='footnote']")
    }
    for sup in section.iterfind(".//{*}sup"):
        is_numerator = (sup.tail or "").startswith(FRACTION_SLASH)
        if sup.text is not None and sup.text.strip() in footnote_numbers and not is_numerator:
            sup.text = None  # the tail is the rest of the sentence and stays


def collect_units(section: ET.Element) -> list[Unit]:
    """Split a section body into Units, in document order.

    Text directly under the section (a lone content, or a chapeau before numbered children)
    becomes a unit labelled "". Each numbered element becomes a unit, followed by the units of
    its numbered children and of the text printed after them.
    """
    units: list[Unit] = []
    # A chapeau directly under the section ("Sections 116 through 126 of this title do not—")
    # introduces the numbered elements after it, so it starts their lead-in.
    section_lead_in: list[str] = []
    for child in section:
        tag = local_name(child.tag)
        if tag in STRUCTURAL_TAGS:
            add_numbered_units(child, parent_label="", ancestor_texts=section_lead_in, units=units)
        elif tag not in SECTION_METADATA_TAGS and not is_skipped_in_body_text(child):
            text = flatten_text(child)
            add_unit(units, label="", text=text, lead_in="")
            if tag == "chapeau" and text:
                section_lead_in = [text]
    return units


def add_numbered_units(
    element: ET.Element, parent_label: str, ancestor_texts: list[str], units: list[Unit]
) -> None:
    """Add the unit of one numbered element, then those of its children, in document order."""
    label = parent_label + child_text(element, "num")
    text = own_text(element)
    add_unit(units, label, text, lead_in=" ".join(ancestor_texts))
    # A chunk that starts inside this element needs the element's own words as its lead-in.
    inner_texts = [*ancestor_texts, text] if text else ancestor_texts
    for child in element:
        tag = local_name(child.tag)
        if tag in STRUCTURAL_TAGS:
            add_numbered_units(child, label, inner_texts, units)
        elif tag in TRAILING_TEXT_TAGS:
            add_unit(units, label, flatten_text(child), lead_in=" ".join(inner_texts))


def own_text(element: ET.Element) -> str:
    """Num, heading, chapeau and content of a numbered element: everything except its numbered
    children and the text printed after them."""
    parts: list[str] = []
    for child in element:
        tag = local_name(child.tag)
        if tag in STRUCTURAL_TAGS or tag in TRAILING_TEXT_TAGS or is_skipped_in_body_text(child):
            continue
        parts.append(flatten_text(child))
    return " ".join(part for part in parts if part)


def add_unit(units: list[Unit], label: str, text: str, lead_in: str) -> None:
    """Append a unit unless its text is empty."""
    if text:
        units.append(Unit(label=label, text=text, lead_in=lead_in))


def child_text(element: ET.Element, name: str) -> str:
    """Flattened text of the first direct child named `name`, or "" if there is none."""
    for child in element:
        if local_name(child.tag) == name:
            return flatten_text(child)
    return ""


def flatten_text(element: ET.Element) -> str:
    """The readable text of an element.

    Inline markup keeps its words; notes, source credits and footnote markers nested inside are
    dropped; each XHTML table row becomes a line of cells separated by " | ".
    """
    pieces: list[str] = []
    append_text(element, pieces)
    lines = (normalise(line) for line in "".join(pieces).split(TABLE_ROW_SEPARATOR))
    return TABLE_ROW_SEPARATOR.join(line for line in lines if line)


def append_text(element: ET.Element, pieces: list[str]) -> None:
    """Append the text of `element` and its descendants, but not its tail, to `pieces`."""
    tag = local_name(element.tag)
    if tag == TABLE_ROW_TAG:
        pieces.append(table_row_text(element))
        return
    if tag in BLOCK_TAGS:
        pieces.append(" ")
    if element.text:
        pieces.append(WHITESPACE_RUN.sub(" ", element.text))
    for child in element:
        if not is_skipped_in_body_text(child):
            append_text(child, pieces)
        # The tail of a skipped child is the rest of the sentence: "through [1][note] 126 of".
        if child.tail:
            pieces.append(WHITESPACE_RUN.sub(" ", child.tail))
    if tag in BLOCK_TAGS:
        pieces.append(" ")


def table_row_text(row: ET.Element) -> str:
    """One XHTML table row as a line of its cells' text, separated by " | "."""
    cells = [flatten_text(cell) for cell in row if local_name(cell.tag) in TABLE_CELL_TAGS]
    if not any(cells):
        return ""  # a spacer row; it would flatten to a line of bare "|"
    return TABLE_ROW_SEPARATOR + TABLE_CELL_SEPARATOR.join(cells) + TABLE_ROW_SEPARATOR


def is_skipped_in_body_text(element: ET.Element) -> bool:
    """True for notes, credits, tables of contents and footnote markers."""
    tag = local_name(element.tag)
    if tag in SKIP_IN_BODY_TEXT:
        return True
    return tag == "ref" and FOOTNOTE_MARKER_CLASS in element.get("class", "").split()


def local_name(tag: str) -> str:
    """'{http://xml.house.gov/schemas/uslm/1.0}section' -> 'section'.

    USLM mixes XHTML elements (tables, p, span) into its own, so tags are compared by local name.
    """
    return tag.rpartition("}")[2]
