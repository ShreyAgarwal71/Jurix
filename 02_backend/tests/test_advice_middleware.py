from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.core.advice_middleware import COVERED, AdviceLanguageMiddleware

CLEAN = "A landlord has 45 days to return the deposit [1]."
DIRECTIVE = "You should file a claim [1]."


def make_client(covered=COVERED, answer=CLEAN, excerpt="You should file a claim."):
    app = FastAPI()
    app.add_middleware(AdviceLanguageMiddleware, covered=covered)

    @app.post("/intake/{qid}/answer")
    def answer_route(qid: str):
        if qid == "missing":
            raise HTTPException(404, "no such request")
        if qid == "list":
            return [answer]
        return {"answer": answer, "citations": [{"excerpt": excerpt}]}

    @app.get("/sources/{sid}")
    def source_route(sid: int):
        return {"full_text": "You should file a claim within two years."}

    return TestClient(app)


def test_clean_answer_passes_unchanged_with_clean_header():
    res = make_client().post("/intake/q1/answer")
    assert res.status_code == 200
    assert res.json()["answer"] == CLEAN
    assert res.headers["x-advice-check"] == "clean"


def test_verbatim_source_text_is_never_scanned():
    client = make_client()  # excerpt and source view both contain "You should"
    assert client.post("/intake/q1/answer").headers["x-advice-check"] == "clean"
    source = client.get("/sources/1")
    assert source.status_code == 200
    assert "x-advice-check" not in source.headers


def test_flagged_answer_is_replaced_with_an_api_error():
    res = make_client(answer=DIRECTIVE).post("/intake/q1/answer")
    body = res.json()
    assert res.status_code == 502
    assert body["error"]["code"] == "advice_language_detected"
    assert "answer" not in body
    assert res.headers["x-advice-check"] == "flagged"


def test_warning_names_the_rule_not_the_phrase(caplog):
    make_client(answer=DIRECTIVE).post("/intake/q1/answer")
    (record,) = caplog.records
    assert record.levelname == "WARNING"
    assert "second_person_directive" in record.getMessage()
    assert "You should" not in record.getMessage()


def test_error_responses_pass_through_untouched():
    res = make_client().post("/intake/missing/answer")
    assert res.status_code == 404
    assert res.json() == {"detail": "no such request"}
    assert "x-advice-check" not in res.headers


def test_non_object_json_body_passes_through_untouched():
    res = make_client(answer=DIRECTIVE).post("/intake/list/answer")
    assert res.status_code == 200
    assert res.json() == [DIRECTIVE]
    assert "x-advice-check" not in res.headers


def test_empty_covered_list_scans_nothing():
    res = make_client(covered=[], answer=DIRECTIVE).post("/intake/q1/answer")
    assert res.status_code == 200
    assert res.json()["answer"] == DIRECTIVE
    assert "x-advice-check" not in res.headers
