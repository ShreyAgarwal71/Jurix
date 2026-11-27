"""Exercise urgency wiring without live AI calls or a running database."""

import json

import pytest

from app.models.research_query import ResearchQuery
from app.services import extraction


@pytest.mark.parametrize("dismissed", [False, True])
@pytest.mark.parametrize("has_facts", [False, True])
@pytest.mark.parametrize("model_detects_notice", [False, True])
def test_extraction_saves_flags_and_preserves_dismissal(
    monkeypatch, dismissed, has_facts, model_detects_notice
):
    query = ResearchQuery(
        id="urgency-query",
        user_id="owner",
        description="I received an eviction notice. My hearing is tomorrow.",
        facts_status="ready_for_review",
        urgency_flags=[],
        urgency_dismissed=dismissed,
    )

    class FakeSession:
        commits = 0

        def execute(self, statement, params=None):
            assert str(statement) == "SELECT app.lock_history_owner(:owner)"
            assert params == {"owner": query.user_id}

        def scalar(self, statement):
            return query

        def commit(self):
            self.commits += 1

    class FakeClient:
        def generate(self, prompt):
            return json.dumps(
                {
                    "facts": ["The user received a notice."] if has_facts else [],
                    "clarifying_questions": [] if has_facts else ["What happened?"],
                    "urgency_flags": (
                        [{"kind": "eviction_notice", "evidence": "eviction notice"}]
                        if model_detects_notice
                        else []
                    ),
                }
            )

    monkeypatch.setattr(extraction, "extraction_client", FakeClient)
    session = FakeSession()
    response = extraction.extract_intake_facts(session, "owner", query.id)

    assert session.commits == 1
    assert query.urgency_flags == [flag.model_dump() for flag in response.urgency.flags]
    assert query.extracted_facts == [fact.model_dump() for fact in response.facts]
    assert query.urgency_dismissed is dismissed
    assert response.urgency.dismissed is dismissed
    assert response.status == ("ready_for_review" if has_facts else "needs_detail")
    assert query.facts_status == response.status
    assert len(response.urgency.flags) == 2
    assert response.urgency.flags[0].kind == "eviction_notice"
    assert response.urgency.flags[0].detected_by == (
        "model" if model_detects_notice else "phrase_fallback"
    )
    assert response.urgency.flags[1].kind == "court_date"
    assert response.urgency.flags[1].detected_by == "phrase_fallback"
