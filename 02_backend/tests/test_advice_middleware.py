import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.core.advice_middleware import AdviceLanguageMiddleware

CLEAN = "A landlord has 45 days to return the deposit [1]."
DIRECTIVE = "You should file a claim [1]."


def make_client(mode="flag", answer=CLEAN, excerpt="You should file a claim."):
    app = FastAPI()
    app.add_middleware(AdviceLanguageMiddleware, mode=mode)

    @app.post("/intake/{qid}/answer")
    def answer_route(qid: str):
        if qid == "missing":
            raise HTTPException(404, "no such request")
        return {"answer": answer, "citations": [{"excerpt": excerpt}]}

    @app.get("/sources/{sid}")
    def source_route(sid: int):
        return {"full_text": "You should file a claim within two years."}

    return TestClient(app)


def test_clean_answer_gets_empty_flags_and_clean_header():
    res = make_client().post("/intake/q1/answer")
    assert res.status_code == 200
    assert res.json()["advice_flags"] == []
    assert res.headers["x-advice-check"] == "clean"


def test_directive_answer_is_flagged_but_left_unchanged_in_flag_mode():
    res = make_client(answer=DIRECTIVE).post("/intake/q1/answer")
    body = res.json()
    assert res.status_code == 200
    assert body["answer"] == DIRECTIVE
    assert [f["rule"] for f in body["advice_flags"]] == ["second_person_directive"]
    assert res.headers["x-advice-check"] == "flagged"


def test_verbatim_source_text_is_never_scanned():
    client = make_client()  # excerpt and source view both contain "You should"
    assert client.post("/intake/q1/answer").json()["advice_flags"] == []
    source = client.get("/sources/1")
    assert "advice_flags" not in source.json()
    assert "x-advice-check" not in source.headers


def test_block_mode_replaces_a_flagged_answer_with_an_api_error():
    res = make_client(mode="block", answer=DIRECTIVE).post("/intake/q1/answer")
    body = res.json()
    assert res.status_code == 502
    assert body["error"]["code"] == "advice_language_detected"
    assert "answer" not in body


def test_block_mode_still_passes_clean_answers():
    res = make_client(mode="block").post("/intake/q1/answer")
    assert res.status_code == 200 and res.json()["answer"] == CLEAN


def test_error_responses_pass_through_untouched():
    res = make_client().post("/intake/missing/answer")
    assert res.status_code == 404
    assert res.json() == {"detail": "no such request"}
    assert "x-advice-check" not in res.headers


def test_unknown_mode_is_rejected():
    with pytest.raises(ValueError):
        AdviceLanguageMiddleware(None, mode="shout")