"""Helpers shared by the statute parser tests: in-memory zips and a fake download."""

import io
import zipfile
from typing import IO

import pytest

from app.ingestion.statutes import download


def zip_bytes(members: dict[str, bytes]) -> bytes:
    """A zip archive holding `members` (file name -> content), built in memory."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in members.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def stub_fetch(monkeypatch: pytest.MonkeyPatch, body: bytes) -> list[str]:
    """Make download.fetch write `body` instead of downloading; return the URLs it is asked for.

    Tests must not use the network: uscode.house.gov is sometimes down for maintenance, iga.in.gov
    serves an app shell to unexpected clients, and what both serve changes with every release.
    """
    requested: list[str] = []

    def fetch(url: str, out: IO[bytes]) -> None:
        requested.append(url)
        out.write(body)

    monkeypatch.setattr(download, "fetch", fetch)
    return requested


def forbid_fetch(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make any download attempt fail the test, for cases that must be served from disk."""

    def fetch(url: str, out: IO[bytes]) -> None:
        raise AssertionError(f"network must not be used (tried to fetch {url})")

    monkeypatch.setattr(download, "fetch", fetch)
