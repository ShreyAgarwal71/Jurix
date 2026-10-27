"""T-53: real API/database/search handoffs; only identity and external LLM calls are faked.

Synthetic case/statute rows use real embeddings. Test transactions roll back all records.
This verifies the service flow, not Clerk's hosted login or a live model's accuracy.
"""

import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.client import ModelTimeoutError
from app.core.auth import get_current_user
from app.core.db import engine, get_db
from app.main import app
from app.models import Answer, ResearchQuery, Retrieval
from app.services import answers, extraction
from app.services.generation import CLAIM_REPLY_FORMAT, NOT_SUPPORTED, SUPPORTED
from tests.retrieval.helpers import add_cases, add_statutes

OWNER = "test-full-flow-owner"
DESCRIPTION = "My pet iguana escaped and chewed the irrigation hoses in my landlord's greenhouse. The landlord wants $900 for repairs."
CORRECTED = "The user reports that their pet iguana damaged greenhouse irrigation hoses and the landlord requests $800 for repairs."
PASSAGE = "A tenant whose pet iguana damages the landlord's greenhouse irrigation hoses must pay the cost of repairing the greenhouse hoses."


class Extractor:
    def generate(self, prompt):
        return json.dumps(
            {
                "facts": [
                    "The landlord requests $900 for greenhouse repairs.",
                    "The user reports an escaped pet iguana.",
                ],
                "clarifying_questions": [],
            }
        )


class WriterAndJudge:
    def __init__(self, source_id):
        self.source_id = str(source_id)
        self.prompts = []
        self.verdicts = []

    def generate(self, prompt):
        self.prompts.append(prompt)
        if CLAIM_REPLY_FORMAT in prompt:  # T-86: nothing unstated
            return json.dumps({"unstated": []})
        return json.dumps(
            {
                "sentences": [
                    {"sentence": PASSAGE, "source_ids": [self.source_id]},
                    {
                        "sentence": "An unrelated unsupported assertion.",
                        "source_ids": [self.source_id],
                    },
                    {"sentence": "An uncited assertion.", "source_ids": []},
                ]
            }
        )

    def classify(self, text, labels):
        self.verdicts.append(text)
        return NOT_SUPPORTED if "unrelated unsupported assertion" in text.lower() else SUPPORTED


@pytest.fixture
def flow(monkeypatch):
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as db:
            (statute,) = add_statutes(db, [PASSAGE], jurisdiction="US-IN")
            (case,) = add_cases(db, [PASSAGE], jurisdiction="US-IN")
            writer = WriterAndJudge(statute.id)
            monkeypatch.setattr(extraction, "extraction_client", lambda: Extractor())
            monkeypatch.setattr(answers, "generation_client", lambda: writer)
            app.dependency_overrides[get_db] = lambda: db
            app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
                clerk_user_id=OWNER
            )
            try:
                with TestClient(app) as client:
                    yield client, db, statute, case, writer
            finally:
                app.dependency_overrides.pop(get_db, None)
                app.dependency_overrides.pop(get_current_user, None)
        transaction.rollback()


def reviewed_intake(client):
    response = client.post(
        "/intake",
        json={"jurisdiction": "US-IN", "issue_category": "housing", "description": DESCRIPTION},
    )
    assert response.status_code == 201
    query_id = response.json()["query_id"]
    assert client.post("/research/retrieve", json={"query_id": query_id}).status_code == 409
    extracted = client.post(f"/intake/{query_id}/extract")
    assert extracted.status_code == 200
    fact = extracted.json()["facts"][0]
    fact["text"] = CORRECTED
    confirmed = client.put(f"/intake/{query_id}/facts", json={"facts": [fact]})
    assert confirmed.status_code == 200
    return query_id, fact


def retrieve(client, query_id):
    response = client.post("/research/retrieve", json={"query_id": query_id})
    assert response.status_code == 200
    return response.json()


def test_complete_flow_uses_corrected_facts_and_opens_validated_evidence(flow):
    client, db, statute, case, writer = flow
    query_id, fact = reviewed_intake(client)
    # Change confirmed facts before searching, so hardcoded revision 1 cannot pass this test.
    fact["text"] = CORRECTED + " The user disputes the requested amount."
    confirmation = client.put(f"/intake/{query_id}/facts", json={"facts": [fact]})
    assert confirmation.json()["facts_revision"] == 2
    retrieved = retrieve(client, query_id)
    assert retrieved["status"] == "results_found"
    assert retrieved["facts_revision"] == 2
    hits = {hit["source_id"]: hit for hit in retrieved["hits"]}
    assert str(statute.id) in hits and str(case.id) in hits
    assert all(hit["jurisdiction"] in ("US-IN", "US-FED") for hit in hits.values())
    snapshot = db.get(Retrieval, retrieved["retrieval_id"])
    assert fact["text"] in snapshot.search_text
    assert db.get(ResearchQuery, query_id).confirmed_facts == [fact]
    response = client.post("/research/generate", json={"retrieval_id": snapshot.id})
    assert response.status_code == 200
    answer = response.json()
    assert answer["query_id"] == query_id
    assert answer["retrieval_id"] == snapshot.id
    assert answer["facts_revision"] == 2
    assert answer["status"] == "answered"
    assert answer["word_count"] <= 200
    assert [sentence["text"] for sentence in answer["sentences"]] == [PASSAGE]
    assert len(writer.verdicts) == 2  # cited unsupported sentence checked; uncited one dropped
    assert fact["text"] in writer.prompts[0]
    assert "$900" not in writer.prompts[0]
    assert "The user reports an escaped pet iguana." not in writer.prompts[0]
    citation = answer["sentences"][0]["citations"][0]
    assert citation["validated"] is True
    assert citation["source_id"] in hits
    source = client.get(f"/sources/{citation['source_id']}")
    assert source.status_code == 200
    assert hits[citation["source_id"]]["excerpt"] == source.json()["full_text"] == PASSAGE
    assert source.json()["citation"] == citation["citation"]
    assert source.json()["source_type"] == "statute"
    assert source.json()["source_url"] == statute.source_url
    # Reload returns stored validation rather than asking the external model again.
    assert client.post("/research/generate", json={"retrieval_id": snapshot.id}).json() == answer
    assert len(writer.prompts) == 2  # T-86: the draft and one second check for the kept sentence
    # Changed facts invalidate even a cached answer for an older retrieval.
    fact["text"] += " The amount remains disputed."
    client.put(f"/intake/{query_id}/facts", json={"facts": [fact]})
    stale = client.post("/research/generate", json={"retrieval_id": snapshot.id})
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "stale_retrieval"
    assert len(writer.prompts) == 2  # T-86: still the draft and the one second check


def test_real_retrieval_cannot_be_generated_by_another_user(flow):
    client, _db, _statute, _case, writer = flow
    query_id, _ = reviewed_intake(client)
    retrieved = retrieve(client, query_id)
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        clerk_user_id="other-flow-user"
    )
    assert client.post("/research/retrieve", json={"query_id": query_id}).status_code == 404
    response = client.post("/research/generate", json={"retrieval_id": retrieved["retrieval_id"]})
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "retrieval_not_found"
    assert writer.prompts == []


def test_validation_failure_does_not_store_an_unchecked_answer(flow, monkeypatch):
    client, db, _statute, _case, writer = flow
    query_id, _ = reviewed_intake(client)
    retrieved = retrieve(client, query_id)

    def unavailable_judge(text, labels):
        raise ModelTimeoutError()

    monkeypatch.setattr(writer, "classify", unavailable_judge)
    response = client.post("/research/generate", json={"retrieval_id": retrieved["retrieval_id"]})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "validation_unavailable"
    assert db.scalar(select(Answer).where(Answer.retrieval_id == retrieved["retrieval_id"])) is None


def test_no_relevant_results_never_reach_answer_generation(flow, monkeypatch):
    client, db, _statute, _case, writer = flow
    description = "What is a good recipe for banana bread with walnuts and chocolate chips at home?"

    class RecipeExtractor:
        def generate(self, prompt):
            return json.dumps(
                {
                    "facts": [
                        "The user asks for a banana bread recipe with walnuts and chocolate chips."
                    ],
                    "clarifying_questions": [],
                }
            )

    monkeypatch.setattr(extraction, "extraction_client", lambda: RecipeExtractor())
    created = client.post(
        "/intake",
        json={"jurisdiction": "US-IN", "issue_category": "other", "description": description},
    )
    assert created.status_code == 201
    query_id = created.json()["query_id"]
    extracted = client.post(f"/intake/{query_id}/extract").json()
    assert (
        client.put(f"/intake/{query_id}/facts", json={"facts": extracted["facts"]}).status_code
        == 200
    )
    retrieved = retrieve(client, query_id)
    assert retrieved["status"] == "no_relevant_results"
    assert retrieved["hits"] == []
    response = client.post("/research/generate", json={"retrieval_id": retrieved["retrieval_id"]})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "no_retrieval_results"
    assert writer.prompts == []
    assert db.scalar(select(Answer).where(Answer.retrieval_id == retrieved["retrieval_id"])) is None
