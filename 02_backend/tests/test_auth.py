import time

import jwt
import pytest
from fastapi import HTTPException

from app.core.auth import get_verified_identity
from app.core.config import settings
from tests.jwt_helpers import OTHER_PRIVATE_PEM, PUBLIC_PEM, make_token


@pytest.fixture(autouse=True)
def clerk_key(monkeypatch):
    monkeypatch.setattr(settings, "clerk_jwt_key", PUBLIC_PEM)


def invalid_tokens():
    now = int(time.time())
    return {
        "expired": make_token(iat=now - 7200, nbf=now - 7200, exp=now - 3600),
        "not_yet_valid": make_token(iat=now + 3600, nbf=now + 3600, exp=now + 7200),
        "wrong_signing_key": make_token(key=OTHER_PRIVATE_PEM),
        "hs256_confusion": make_token(key="x" * 32, algorithm="HS256"),
        "alg_none": jwt.encode(
            {"sub": "auth-test-user", "nbf": now - 5, "exp": now + 60},
            None,
            algorithm="none",
        ),
        "garbage": "not.a.jwt",
        "missing_sub": make_token(drop=("sub",)),
        "empty_sub": make_token(sub=""),
        "missing_exp": make_token(drop=("exp",)),
        "missing_nbf": make_token(drop=("nbf",)),
    }


def test_valid_token_returns_identity():
    identity = get_verified_identity(make_token(sub="auth-test-user"))
    assert identity["sub"] == "auth-test-user"
    assert identity["email"] == "auth-test@example.com"


def test_small_clock_skew_is_tolerated():
    soon = int(time.time()) + 5
    identity = get_verified_identity(make_token(iat=soon, nbf=soon))
    assert identity["sub"] == "auth-test-user"


@pytest.mark.parametrize("case", list(invalid_tokens()))
def test_invalid_token_rejected_with_same_error(case):
    with pytest.raises(HTTPException) as exc:
        get_verified_identity(invalid_tokens()[case])
    assert exc.value.status_code == 401
    assert exc.value.detail == "authentication_required"


def test_missing_server_key_returns_503(monkeypatch):
    monkeypatch.setattr(settings, "clerk_jwt_key", "")
    with pytest.raises(HTTPException) as exc:
        get_verified_identity(make_token())
    assert exc.value.status_code == 503
    assert exc.value.detail == "authentication_unavailable"
