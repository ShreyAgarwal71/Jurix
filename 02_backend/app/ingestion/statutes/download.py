"""Download files over HTTP for the statute sources (the U.S. Code and the Indiana Code).

Two quirks of the official sites shape this module:
- Both can answer a failed request with an ordinary web page and status 200 instead of an error
  status (a maintenance page, or an app shell), so download_file saves whatever comes back and
  each caller checks that the file it got is the file it asked for.
- iga.in.gov sends that app shell instead of the file to clients whose User-Agent it does not
  accept, such as the defaults of curl and python-requests, so every request sends USER_AGENT.
"""

import http.client
import logging
import shutil
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import IO

log = logging.getLogger(__name__)

USER_AGENT = "Mozilla/5.0 (compatible; Jurix-ingest/0.1; +https://github.com/ShreyAgarwal71/Jurix)"
HTTP_TIMEOUT_SECONDS = 60


def fetch(url: str, out: IO[bytes]) -> None:
    """Copy the body of `url` into `out`; any failure is raised as an OSError naming the URL.

    A download cut short raises http.client.IncompleteRead, which is not an OSError. It is turned
    into one so that callers, such as the refresh's retries, handle every failed request alike.
    """
    log.info("Fetching %s", url)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT_SECONDS) as response:
            shutil.copyfileobj(response, out)
    except (OSError, http.client.HTTPException) as error:
        # urllib's messages ("HTTP Error 404: Not Found") do not say which URL failed.
        raise OSError(f"Could not fetch {url}: {error}") from error


def download_file(url: str, target: Path) -> None:
    """Save the body of `url` as `target`, replacing any file already there.

    The body is written beside the target, to target.part, and renamed at the end, so a failed
    download never leaves a half-written file that a later run would trust. No .part file is
    left behind either way.
    """
    partial = target.with_name(target.name + ".part")
    try:
        with partial.open("wb") as out:
            fetch(url, out)
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)


def download_checked(
    url: str, target: Path, is_valid: Callable[[Path], bool], expected: str, reuse: bool = True
) -> Path:
    """Download `url` to `target` unless a valid copy is already there; return `target`.

    `is_valid` says whether a file is what the caller asked for (a zip, the right size, ...).
    A file that fails the check after downloading is deleted, so that a later run never trusts
    it, and a ValueError names the URL and what was `expected` instead.

    With reuse=False a copy already there is not trusted to be current: the file is downloaded
    again, to target.new, and replaces `target` only once it passes the check, so a bad download
    never costs the copy that was already there.
    """
    if reuse and target.exists() and is_valid(target):
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    downloaded = target if reuse else target.with_name(target.name + ".new")
    download_file(url, downloaded)
    if not is_valid(downloaded):
        size = downloaded.stat().st_size
        downloaded.unlink()
        raise ValueError(f"Download from {url} is not {expected} ({size} bytes)")
    if downloaded != target:
        downloaded.replace(target)
    return target
