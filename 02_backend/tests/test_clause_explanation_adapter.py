import json

import pytest

from app.models.clause import Clause
from app.services.clause_explanation import explain_batch
from app.services.clause_explanation_adapter import prepare_explanation_batch


def clause(position, document_id="doc"):
    return Clause(
        id=f"clause-{position}",
        document_id=document_id,
        position=position,
        text=f"Term {position}\nExact text.",
    )


def test_later_batch_preserves_positions_text_and_id_mapping():
    saved = [clause(12), clause(11)]
    prompts, ids = prepare_explanation_batch(saved)
    assert [c.number for c in prompts] == ["11", "12"]
    assert [c.text for c in prompts] == [saved[1].text, saved[0].text]

    class Client:
        def generate(self, prompt):
            assert '<clause number="11">' in prompt
            assert '<clause number="12">' in prompt
            return json.dumps(
                {"explanations": {"11": "First explanation.", "12": "Second explanation."}}
            )

    result = explain_batch(Client(), prompts)
    assert {ids[n]: text for n, text in result.items()} == {
        "clause-11": "First explanation.",
        "clause-12": "Second explanation.",
    }


@pytest.mark.parametrize(
    "saved",
    [
        [],
        [clause(i) for i in range(1, 12)],
        [clause(1), clause(1)],
        [clause(1), clause(2, "other")],
        [Clause(document_id="doc", position=1, text="Unsaved")],
    ],
)
def test_invalid_batches_are_rejected(saved):
    with pytest.raises(ValueError):
        prepare_explanation_batch(saved)
