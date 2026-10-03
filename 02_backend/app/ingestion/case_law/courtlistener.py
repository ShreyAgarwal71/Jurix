"""Fetch court opinions from CourtListener's REST API (v4).

A run lists a court's published opinions through the search endpoint, newest first, then fetches
each opinion's text from the opinions endpoint. Parsing the responses into Opinions is below the
fetching code.

Quirks of the API that shape this module:
- Every request needs an API token (settings.courtlistener_api_token, from .env).
- The rate limit is low: 5 requests a minute was observed for a new account. Every request waits
  its turn (REQUEST_INTERVAL_SECONDS), and a 429 response is retried after the number of seconds
  its Retry-After header gives. A long run is therefore slow (about 12 s per opinion), so each
  opinion response is cached on disk and a re-run fetches only opinions it has not seen.
- Listing opinions through /clusters/ filtered by court timed out after 60 s, so listing goes
  through /search/, which answers in under a second. Search pages are not cached: they change as
  courts file new opinions, and one page lists 20 cases.
"""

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
# Cached API responses; 02_backend/data/ is git-ignored.
DATA_DIR = Path(__file__).resolve().parents[3] / "data" / "case_law" / "courtlistener"
USER_AGENT = "Jurix-ingest/0.1 (+https://github.com/ShreyAgarwal71/Jurix)"
HTTP_TIMEOUT_SECONDS = 60
# 60 s / 5 requests, plus a margin so that clock jitter never makes a sixth request in a minute.
REQUEST_INTERVAL_SECONDS = 12.5
# Tries per request: the first, then retries after a 429, a server error, or a timeout.
MAX_ATTEMPTS = 4
# How long to wait after a 429 that has no usable Retry-After header.
DEFAULT_RETRY_AFTER_SECONDS = 60
# The opinion fields the parser reads; asking for only these keeps responses small.
OPINION_FIELDS = (
    "id",
    "type",
    "cluster_id",
    "absolute_url",
    "download_url",
    "plain_text",
    "html_with_citations",
)


class CourtListenerError(RuntimeError):
    """A request that failed for good: refused, or still failing after MAX_ATTEMPTS tries."""


class Throttle:
    """Spaces calls to wait() at least `interval` seconds apart."""

    def __init__(self, interval: float) -> None:
        self.interval = interval
        self.last: float | None = None  # time.monotonic() of the previous call

    def wait(self) -> None:
        if self.last is not None:
            remaining = self.interval - (time.monotonic() - self.last)
            if remaining > 0:
                time.sleep(remaining)
        self.last = time.monotonic()


# One throttle for the whole process: the rate limit counts every request from this token.
throttle = Throttle(REQUEST_INTERVAL_SECONDS)


# --- Requests ------------------------------------------------------------------------------------


def request_json(url: str) -> Any:
    """GET `url` once and decode its JSON body. Raises urllib's errors unchanged.

    The only function here that uses the network, so that tests can replace it.
    """
    token = settings.courtlistener_api_token
    if not token:
        raise CourtListenerError(
            "COURTLISTENER_API_TOKEN is not set; add it to .env (see .env.example)"
        )
    headers = {"Authorization": f"Token {token}", "User-Agent": USER_AGENT}
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT_SECONDS) as response:
        return json.load(response)


def fetch_json(url: str) -> Any:
    """GET `url` as JSON, waiting for the throttle first and retrying what a retry can fix.

    Retries a 429 after its Retry-After delay, and a server error (5xx), timeout, or dropped
    connection after REQUEST_INTERVAL_SECONDS. Any other HTTP error, such as 401 for a bad token,
    is raised at once as a CourtListenerError.
    """
    for attempt in range(1, MAX_ATTEMPTS + 1):
        throttle.wait()
        try:
            return request_json(url)
        except urllib.error.HTTPError as error:
            if error.code == 429:
                delay = retry_after_seconds(error)
            elif error.code >= 500:
                delay = REQUEST_INTERVAL_SECONDS
            else:
                hint = " (check COURTLISTENER_API_TOKEN)" if error.code in (401, 403) else ""
                raise CourtListenerError(
                    f"{url}: HTTP {error.code} {error.reason}{hint}"
                ) from error
            reason = f"HTTP {error.code}"
        # HTTPError is a URLError too, so it must be caught first, above.
        except (TimeoutError, urllib.error.URLError) as error:
            delay, reason = REQUEST_INTERVAL_SECONDS, str(error)
        if attempt == MAX_ATTEMPTS:
            raise CourtListenerError(f"{url}: still failing after {MAX_ATTEMPTS} tries ({reason})")
        log.warning("%s: %s; retrying in %.0f s", url, reason, delay)
        time.sleep(delay)
    raise AssertionError("unreachable")  # the loop always returns or raises


def retry_after_seconds(error: urllib.error.HTTPError) -> float:
    """The wait a 429 response asks for, in seconds, plus one to be safe."""
    value = error.headers.get("Retry-After") if error.headers else None
    try:
        return float(value) + 1
    except (TypeError, ValueError):
        return DEFAULT_RETRY_AFTER_SECONDS


# --- Listing and fetching opinions ---------------------------------------------------------------


def search_url(court_id: str, filed_after: date | None = None) -> str:
    """The first search page of a court's published opinions, newest first."""
    params = {
        "type": "o",  # opinions
        "court": court_id,
        "stat_Published": "on",
        "order_by": "dateFiled desc",
    }
    if filed_after is not None:
        params["filed_after"] = filed_after.isoformat()
    return f"{API_BASE_URL}search/?{urlencode(params)}"


def iter_search_results(
    court_id: str, limit: int | None = None, filed_after: date | None = None
) -> Iterator[dict[str, Any]]:
    """Yield a court's search results (one per case), newest first, following `next` links.

    Stops after `limit` results if given. Each result names the case's opinions, whose text
    fetch_opinion gets.
    """
    url: str | None = search_url(court_id, filed_after)
    yielded = 0
    while url:
        page = fetch_json(url)
        for result in page["results"]:
            if limit is not None and yielded >= limit:
                return
            yield result
            yielded += 1
        url = page.get("next")


def fetch_opinion(opinion_id: int | str, cache_dir: Path = DATA_DIR) -> dict[str, Any]:
    """One opinion's OPINION_FIELDS, from the cache if fetched before, else from the API."""
    opinion_id = int(opinion_id)  # API ids are integers; this also keeps the path inside cache_dir
    path = cache_dir / "opinions" / f"{opinion_id}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    opinion = fetch_json(
        f"{API_BASE_URL}opinions/{opinion_id}/?{urlencode({'fields': ','.join(OPINION_FIELDS)})}"
    )
    write_json(path, opinion)
    return opinion


def write_json(path: Path, data: Any) -> None:
    """Save `data` as `path`, via a temporary file, so that a crash never leaves half a file
    that a later run would trust."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    try:
        partial.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        partial.replace(path)
    finally:
        partial.unlink(missing_ok=True)
