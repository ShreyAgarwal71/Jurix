"""Fixtures every test gets; tests/retrieval/conftest.py adds the retrieval tests' own."""

import pytest
from pydantic import SecretStr

from app import main
from app.ai.pacing import PACER
from app.core.config import settings


@pytest.fixture(autouse=True)
def fresh_pacer_and_no_startup_jobs(monkeypatch: pytest.MonkeyPatch) -> None:
    """Each test starts with the shared pacer empty, so that no test waits for another's calls
    or holds (the generate calls of tests/test_purdue_genai.py would otherwise sleep a real
    minute), and with the app's startup check of interrupted jobs off (app/main.py): a
    TestClient must not change the dev database's jobs outside the test's transaction.
    """
    PACER.reset()
    monkeypatch.setattr(main, "FAIL_INTERRUPTED_JOBS", False)


@pytest.fixture(autouse=True)
def no_real_clerk_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """No test holds a real Clerk secret key. The settings read the laptop's .env, and a test
    that reached the real ClerkDeletion (app/services/account_deletion.py) with that key would
    send a real request to Clerk. A test that needs a key sets a made-up one itself.
    """
    monkeypatch.setattr(settings, "clerk_secret_key", SecretStr(""))
