"""Download files over HTTP for the statute sources (the U.S. Code and the Indiana Code).

Two quirks of the official sites shape this module:
- Both can answer a failed request with an ordinary web page and status 200 instead of an error
  status (a maintenance page, or an app shell), so download_file saves whatever comes back and
  each caller checks that the file it got is the file it asked for.
- iga.in.gov sends that app shell instead of the file to clients whose User-Agent it does not
  accept, such as the defaults of curl and python-requests, so every request sends USER_AGENT.
"""

import logging
import shutil
import urllib.request
from pathlib import Path
from typing import IO

log = logging.getLogger(__name__)

USER_AGENT = "Mozilla/5.0 (compatible; Jurix-ingest/0.1; +https://github.com/ShreyAgarwal71/Jurix)"
HTTP_TIMEOUT_SECONDS = 60


def fetch(url: str, out: IO[bytes]) -> None:
    """Copy the body of `url` into `out`."""
    log.info("Fetching %s", url)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT_SECONDS) as response:
            shutil.copyfileobj(response, out)
    except OSError as error:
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
