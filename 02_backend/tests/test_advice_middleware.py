from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.core.advice_middleware import COVERED, AdviceLanguageMiddleware

CLEAN = "A landlord has 45 days to return the deposit [1]."
DIRECTIVE = "You should file a claim [1]."


def make_client(
    covered=COVERED, answer=CLEAN, excerpt="You should file a claim.", sentences=(CLEAN,)
):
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

    @app.post("/research/generate")
    def generate_route():
        return {
            "retrieval_id": "r1",
            "status": "answered" if sentences else "insufficient_support",
            "sentences": [
                {
                    "sentence_id": f"sent_{i}",
                    "text": text,
                    "citations": [
                        {
                            "citation_number": 1,
                            "citation": "Ind. Code § 32-31-3-12",
                            "title": "You should file a claim",  # verbatim source text
                        }
                    ],
                }
                for i, text in enumerate(sentences, start=1)
            ],
            "word_count": 9,
            "message": None if sentences else "Not enough support.",
            "case_treatment_notice": "You should check whether a case is still good law.",
        }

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


def test_flagged_error_lists_the_rule_names_only():
    body = make_client(answer=DIRECTIVE).post("/intake/q1/answer").json()
    assert body["error"]["rules"] == ["second_person_directive"]
    assert "You should" not in str(body)


def test_flagged_error_uses_the_common_error_envelope():
    res = make_client(answer=DIRECTIVE).post("/intake/q1/answer")
    body = res.json()
    assert res.status_code == 502
    assert res.headers["x-advice-check"] == "flagged"
    # The three fields the front end reads stay exactly as before.
    assert body["error"]["code"] == "advice_language_detected"
    assert body["error"]["message"] == (
        "This answer was flagged for advice-style wording and held back."
    )
    assert body["error"]["rules"] == ["second_person_directive"]
    # The same stored answer would be flagged again, so a retry cannot help.
    assert body["error"]["retryable"] is False
    assert body["error"]["details"] == []
    assert isinstance(body["request_id"], str) and body["request_id"]
    assert body["disclaimer"] == "Research, not legal advice."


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


# --- POST /research/generate ---


def test_generate_explanatory_answer_is_returned_unchanged():
    res = make_client().post("/research/generate")
    assert res.status_code == 200
    assert res.headers["x-advice-check"] == "clean"
    assert [s["text"] for s in res.json()["sentences"]] == [CLEAN]


def test_generate_holds_back_an_answer_with_a_directive_sentence():
    client = make_client(sentences=(CLEAN, DIRECTIVE))  # the directive is not the first sentence
    res = client.post("/research/generate")
    body = res.json()
    assert res.status_code == 502
    assert res.headers["x-advice-check"] == "flagged"
    assert body["error"]["code"] == "advice_language_detected"
    assert body["error"]["rules"] == ["second_person_directive"]
    assert "sentences" not in body


def test_generate_scans_sentence_text_but_not_citations_or_the_fixed_notice():
    # every citation title and the case-treatment notice in the fake route say "you should"
    res = make_client().post("/research/generate")
    assert res.status_code == 200
    assert res.headers["x-advice-check"] == "clean"


def test_generate_answer_without_support_passes():
    res = make_client(sentences=()).post("/research/generate")
    assert res.status_code == 200
    assert res.json()["status"] == "insufficient_support"
    assert res.headers["x-advice-check"] == "clean"
