# Pulls Indiana court opinions from the CourtListener API (v4).
#
# We list cases with the search endpoint, then fetch each opinion's text separately.
# The API only allows ~5 requests a minute, so every request waits its turn and opinions
# get cached to disk. Listing through /clusters/ timed out for us, which is why we use /search/.

import json
import logging
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from app.core.config import settings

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
# Used in: the opinion parser (next task), which then calls fetch_opinion on each id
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
# Used in: the opinion parser (next task)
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
