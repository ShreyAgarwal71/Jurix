# Pulls Indiana court opinions from the CourtListener API (v4) and turns them into Opinions.
#
# We list cases with the search endpoint, then fetch each opinion's text separately.
# The API only allows ~5 requests a minute, so every request waits its turn and opinions
# get cached to disk. Listing through /clusters/ timed out for us, which is why we use /search/.
#
# The top half of this file fetches, the bottom half parses.

import json
import logging
import re
import time
import urllib.error
import urllib.request
import warnings
from collections import Counter
from collections.abc import Iterable, Iterator
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning

from app.core.config import settings
from app.ingestion.case_law.records import (
    COURTS,
    DUPLICATE,
    MALFORMED,
    NO_CITATION,
    NO_TEXT,
    Opinion,
)

log = logging.getLogger(__name__)

API_BASE_URL = "https://www.courtlistener.com/api/rest/v4/"
SITE_URL = "https://www.courtlistener.com"
DATA_DIR = Path(__file__).resolve().parents[3] / "data" / "case_law" / "courtlistener"
USER_AGENT = "Jurix-ingest/0.1 (+https://github.com/ShreyAgarwal71/Jurix)"
HTTP_TIMEOUT_SECONDS = 60

# 5 requests/min = one every 12s, plus a little slack
REQUEST_INTERVAL_SECONDS = 12.5
MAX_ATTEMPTS = 4
DEFAULT_RETRY_AFTER_SECONDS = 60

# only ask for the fields we actually use
OPINION_FIELDS = "id,type,cluster_id,absolute_url,download_url,plain_text,html_with_citations"

_last_request_time = None


# Error for a request that failed for good (bad token, or still failing after every retry).
# Raised by: fetch_json, request_json
class CourtListenerError(RuntimeError):
    pass


# Sleeps until REQUEST_INTERVAL_SECONDS have passed since the last request.
# Input: none
# Output: none (just waits)
# Used in: fetch_json, before every request
def wait_for_rate_limit():
    global _last_request_time
    if _last_request_time is not None:
        elapsed = time.monotonic() - _last_request_time
        if elapsed < REQUEST_INTERVAL_SECONDS:
            time.sleep(REQUEST_INTERVAL_SECONDS - elapsed)
    _last_request_time = time.monotonic()


# Makes a single GET request with our API token. This is the only function that hits
# the network, so tests swap it out for a fake.
# Input: url, a full API URL
# Output: the response body as parsed JSON
# Used in: fetch_json
def request_json(url: str) -> Any:
    token = settings.courtlistener_api_token
    if not token:
        raise CourtListenerError("COURTLISTENER_API_TOKEN is missing from .env")

    headers = {"Authorization": f"Token {token}", "User-Agent": USER_AGENT}
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT_SECONDS) as response:
        return json.load(response)


# GETs a URL, retrying up to MAX_ATTEMPTS times.
# 429 (rate limited): waits however long the server says.
# 5xx or timeout: waits REQUEST_INTERVAL_SECONDS and tries again.
# Anything else (e.g. 401 bad token) fails right away.
# Input: url, a full API URL
# Output: the response body as parsed JSON
# Used in: iter_search_results, fetch_opinion
def fetch_json(url: str) -> Any:
    for attempt in range(1, MAX_ATTEMPTS + 1):
        wait_for_rate_limit()
        try:
            return request_json(url)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                delay = retry_after_seconds(e)
            elif e.code >= 500:
                delay = REQUEST_INTERVAL_SECONDS
            elif e.code in (401, 403):
                raise CourtListenerError(f"HTTP {e.code} - check your API token") from e
            else:
                raise CourtListenerError(f"HTTP {e.code} for {url}") from e
            problem = f"HTTP {e.code}"
        # has to come after HTTPError since HTTPError is a subclass of URLError
        except (TimeoutError, urllib.error.URLError) as e:
            delay = REQUEST_INTERVAL_SECONDS
            problem = str(e)

        if attempt < MAX_ATTEMPTS:
            log.warning("%s (%s), retrying in %ds", url, problem, delay)
            time.sleep(delay)

    raise CourtListenerError(f"gave up on {url} after {MAX_ATTEMPTS} tries ({problem})")


# Works out how long a 429 response wants us to wait.
# Input: error, the 429 response
# Output: seconds to wait (its Retry-After header + 1, or 60 if the header is missing)
# Used in: fetch_json
def retry_after_seconds(error: urllib.error.HTTPError) -> float:
    try:
        return float(error.headers["Retry-After"]) + 1
    except (TypeError, ValueError, KeyError):
        return DEFAULT_RETRY_AFTER_SECONDS


# Builds the search URL for a court's published opinions, newest first.
# Input: court_id (CourtListener's id, like "ind"), filed_after (optional, skips older ones)
# Output: the URL of the first search page
# Used in: iter_search_results
def search_url(court_id: str, filed_after: date | None = None) -> str:
    params = {
        "type": "o",  # o = opinions
        "court": court_id,
        "stat_Published": "on",
        "order_by": "dateFiled desc",
    }
    if filed_after:
        params["filed_after"] = filed_after.isoformat()
    return f"{API_BASE_URL}search/?{urlencode(params)}"


# Goes through a court's search results page by page, following each page's "next" link.
# Input: court_id, limit (max results, None for all), filed_after (optional)
# Output: yields one search result per case: the case info plus the ids of its opinions
# Used in: iter_opinions
def iter_search_results(
    court_id: str, limit: int | None = None, filed_after: date | None = None
) -> Iterator[dict]:
    url = search_url(court_id, filed_after)
    count = 0
    while url:
        page = fetch_json(url)
        for result in page["results"]:
            if limit is not None and count >= limit:
                return
            yield result
            count += 1
        url = page["next"]


# Gets one opinion's text and details, reading from the cache if we already downloaded it.
# Input: opinion_id (from a search result's "opinions" list), cache_dir (default DATA_DIR)
# Output: dict of the opinion's OPINION_FIELDS
# Used in: iter_opinions
def fetch_opinion(opinion_id: int | str, cache_dir: Path = DATA_DIR) -> dict:
    opinion_id = int(opinion_id)  # makes sure the id can't be used to escape cache_dir
    path = cache_dir / "opinions" / f"{opinion_id}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))

    opinion = fetch_json(f"{API_BASE_URL}opinions/{opinion_id}/?fields={OPINION_FIELDS}")
    write_json(path, opinion)
    return opinion


# Saves data as a JSON file. Writes to a temp file first and then renames it, so if the
# script crashes mid-write we don't end up with a half-written cache file.
# Input: path (where to save), data (anything JSON can hold)
# Output: none (writes the file)
# Used in: fetch_opinion
def write_json(path: Path, data: Any):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


# ---- Parsing --------------------------------------------------------------------------------

# Bluebook month abbreviations, for citations like "(Ind. Ct. App. Oct. 2, 2026)"
MONTHS = [
    "Jan.",
    "Feb.",
    "Mar.",
    "Apr.",
    "May",
    "June",
    "July",
    "Aug.",
    "Sept.",
    "Oct.",
    "Nov.",
    "Dec.",
]

# Indiana appellate docket numbers, like "24A-PL-02270" or "18S-CR-623"
DOCKET_NUMBER = re.compile(r"\d{2}[A-Z]\d{0,2}-[A-Z]{2}-\d+")

# The footer on every PDF page, like
# "Court of Appeals of Indiana | Opinion 24A-PL-2270 | May 30, 2025      Page 1 of 18"
PAGE_FOOTER = re.compile(r"\|.*\bPage \d+ of \d+\s*$")

# Court of Appeals opinions number their paragraphs: "[1]", "[22]"
PARAGRAPH_NUMBER = re.compile(r"\s*\[\d+\]\s")

# Matches a real <p> tag but not <pre>
P_TAG = re.compile(r"<p[\s>]")


# Goes through every published opinion for the given courts and parses each one.
# Input: court_ids (like ["ind", "indctapp"]), skipped (a Counter that gets +1 under the
#        reason for every opinion we skip), limit (max cases per court, None for all),
#        filed_after (optional), cache_dir
# Output: yields an Opinion for every opinion that parsed fine
# Used in: ingest.py
def iter_opinions(
    court_ids: Iterable[str],
    skipped: Counter,
    limit: int | None = None,
    filed_after: date | None = None,
    cache_dir: Path = DATA_DIR,
) -> Iterator[Opinion]:
    seen = set()
    for court_id in court_ids:
        for result in iter_search_results(court_id, limit, filed_after):
            opinion_ids = main_opinion_ids(result)
            if not opinion_ids:
                skip(skipped, MALFORMED, result, "no opinion attached")
                continue

            for opinion_id in opinion_ids:
                if opinion_id in seen:
                    skip(skipped, DUPLICATE, result, f"opinion {opinion_id} already seen")
                    continue
                seen.add(opinion_id)

                opinion = parse_opinion(result, fetch_opinion(opinion_id, cache_dir), skipped)
                if opinion:
                    yield opinion


# Picks which of a case's opinions to ingest. Dissents and concurrences are left out
# since they aren't the court's ruling, and we don't want them showing up as "the law".
# Input: result (from iter_search_results)
# Output: list of opinion ids
# Used in: iter_opinions
def main_opinion_ids(result: dict) -> list[int]:
    return [
        o["id"]
        for o in result.get("opinions", [])
        if "dissent" not in o["type"] and "concur" not in o["type"]
    ]


# Turns one search result plus its fetched opinion into an Opinion.
# Input: result (from iter_search_results), opinion_data (from fetch_opinion),
#        skipped (Counter of skip reasons)
# Output: an Opinion, or None if something we need is missing. The reason gets logged
#         and counted in `skipped`.
# Used in: iter_opinions
def parse_opinion(result: dict, opinion_data: dict, skipped: Counter) -> Opinion | None:
    court = COURTS.get(result.get("court_id"))
    case_name = (result.get("caseName") or "").strip()
    date_filed = result.get("dateFiled")
    if not court or not case_name or not date_filed:
        skip(skipped, MALFORMED, result, "missing court, case name, or date")
        return None

    paragraphs = opinion_paragraphs(opinion_data)
    if not paragraphs:
        skip(skipped, NO_TEXT, result, "opinion has no text")
        return None

    decided = date.fromisoformat(date_filed[:10])
    docket = clean_docket_number(result.get("docketNumber") or "")
    court_abbreviation = result.get("court_citation_string") or court.name
    citation = format_citation(
        result.get("citation") or [], case_name, docket, court_abbreviation, decided
    )
    if not citation:
        skip(skipped, NO_CITATION, result, "no reporter citation or docket number")
        return None

    return Opinion(
        external_id=str(opinion_data["id"]),
        court=court,
        case_name=case_name,
        citation=citation,
        docket_number=docket,
        decision_date=decided,
        source_url=SITE_URL + result["absolute_url"],
        paragraphs=paragraphs,
    )


# Logs why we're skipping a case and counts it.
# Input: skipped (Counter), reason (one of the constants in records.py), result, detail
# Output: none
# Used in: iter_opinions, parse_opinion
def skip(skipped: Counter, reason: str, result: dict, detail: str):
    skipped[reason] += 1
    case = result.get("absolute_url") or result.get("cluster_id")
    log.warning("Skipping %s (%s): %s", case, reason, detail)


# Picks the citation to show for an opinion. Uses the reporter citation if there is one,
# otherwise builds one from the docket number the way you'd cite a slip opinion.
# Input: reporter_citations (list from the API, often empty for recent opinions),
#        case_name, docket, court_abbreviation (like "Ind. Ct. App."), decided
# Output: "113 N.E.3d 611", or "Aegean LLC v. Taggart ..., No. 24A-PL-2270 (Ind. Ct. App.
#         May 30, 2025)", or None if there's no citation and no docket number
# Used in: parse_opinion
def format_citation(
    reporter_citations: list[str],
    case_name: str,
    docket: str,
    court_abbreviation: str,
    decided: date,
) -> str | None:
    if reporter_citations:
        return reporter_citations[0]
    if not docket:
        return None
    when = f"{MONTHS[decided.month - 1]} {decided.day}, {decided.year}"
    return f"{case_name}, No. {docket} ({court_abbreviation} {when})"


# Pulls the docket number out of the API's docketNumber field and strips the zero
# padding the API adds, so it matches what's printed on the opinion.
# Input: raw, like "24A-PL-02270" or "Supreme Court Case 18S-CR-623"
# Output: like "24A-PL-2270" or "18S-CR-623" ("" if raw is empty)
# Used in: parse_opinion
def clean_docket_number(raw: str) -> str:
    match = DOCKET_NUMBER.search(raw)
    docket = match.group(0) if match else raw.strip()
    return re.sub(r"-0+(?=\d+$)", "-", docket)


# Gets an opinion's text as a list of paragraphs. CourtListener gives us two kinds of text:
# older opinions (from printed reporters) come as HTML with real <p> tags, and newer ones
# are just the court's PDF turned into text, which needs cleaning up.
# Input: opinion_data (from fetch_opinion)
# Output: list of paragraphs (empty if there's no text)
# Used in: parse_opinion
def opinion_paragraphs(opinion_data: dict) -> list[str]:
    html = opinion_data.get("html_with_citations") or ""
    if P_TAG.search(html):
        paragraphs = html_paragraphs(html)
        if paragraphs:
            return paragraphs

    text = opinion_data.get("plain_text") or ""
    if not text.strip() and html:
        text = BeautifulSoup(html, "html.parser").get_text()
    return pdf_paragraphs(text)


# Pulls the text out of each <p> tag. Footnote markers in the text are dropped, and
# footnotes are kept as their own paragraphs, starting with "Footnote 1:".
# Input: html (an opinion's html_with_citations)
# Output: list of paragraphs
# Used in: opinion_paragraphs
def html_paragraphs(html: str) -> list[str]:
    # older opinions are actually XML; the HTML parser reads them fine but warns every time
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", XMLParsedAsHTMLWarning)
        soup = BeautifulSoup(html, "html.parser")
    for marker in soup.select("a.footnote"):
        marker.decompose()

    paragraphs = []
    for p in soup.find_all("p"):
        text = " ".join(p.get_text().split())
        if not text:
            continue
        footnote = p.find_parent("footnote")
        if footnote and footnote.get("label"):
            text = f"Footnote {footnote['label']}: {text}"
        paragraphs.append(text)
    return paragraphs


# Cleans up text that came from a court PDF and splits it into paragraphs.
# - drops the cover page (caption, judges, lawyers) if there's more than one page
# - drops the "... | Page 3 of 18" footer on each page
# - joins wrapped lines back into paragraphs. Court of Appeals PDFs are double-spaced, so
#   there one blank line is just line spacing and it takes 2+ to start a new paragraph.
#   A numbered paragraph ("[12] ...") always starts a new one.
# - drops the list of attorneys at the end (starts with "ATTORNEYS FOR APPELLANT ...")
# Input: text (an opinion's plain_text)
# Output: list of paragraphs
# Used in: opinion_paragraphs
def pdf_paragraphs(text: str) -> list[str]:
    pages = text.split("\f")
    if len(pages) > 1:
        pages = pages[1:]

    lines = []
    for page in pages:
        page_lines = [line for line in page.splitlines() if not PAGE_FOOTER.search(line)]
        # trim blank lines at the top and bottom of each page so a page break
        # doesn't look like a paragraph break
        while page_lines and not page_lines[0].strip():
            page_lines.pop(0)
        while page_lines and not page_lines[-1].strip():
            page_lines.pop()
        lines.extend(page_lines)

    blanks_between_paragraphs = 2 if is_double_spaced(lines) else 1
    paragraphs = []
    current = []
    blanks = 0
    for line in lines:
        if not line.strip():
            blanks += 1
            continue
        if current and (blanks >= blanks_between_paragraphs or PARAGRAPH_NUMBER.match(line)):
            paragraphs.append(join_lines(current))
            current = []
        current.append(line.strip())
        blanks = 0
    if current:
        paragraphs.append(join_lines(current))

    # the attorney list always comes last, so cut everything from its heading on
    for i, paragraph in enumerate(paragraphs):
        if paragraph.startswith("ATTORNEY"):
            return paragraphs[:i]
    return paragraphs


# Checks whether PDF text is double-spaced, meaning most lines of text are followed by
# exactly one blank line and then more text.
# Input: lines of PDF text
# Output: True if double-spaced
# Used in: pdf_paragraphs
def is_double_spaced(lines: list[str]) -> bool:
    one_blank = 0
    no_blank = 0
    for i in range(len(lines) - 2):
        if not lines[i].strip():
            continue
        if lines[i + 1].strip():
            no_blank += 1
        elif lines[i + 2].strip():
            one_blank += 1
    return one_blank > no_blank


# Joins a paragraph's wrapped lines into one string. A line ending in a dash
# ("twenty-" / "three") gets joined without a space.
# Input: lines of one paragraph
# Output: the paragraph as one line
# Used in: pdf_paragraphs
def join_lines(lines: list[str]) -> str:
    text = ""
    for line in lines:
        if text and not text.endswith(("-", "—")):
            text += " "
        text += line
    return " ".join(text.split())
