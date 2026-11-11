import json

from app.ai.client import ModelTimeoutError
from app.services.clause_splitting import split_clauses
from app.services.measure_classification import load_samples, measure


class FakeClient:
    def __init__(self, replies):
        self.replies = iter(replies)
        self.calls = 0

    def generate(self, prompt):
        self.calls += 1
        reply = next(self.replies)
        if isinstance(reply, Exception):
            raise reply
        return reply


def label(category, quote="renews automatically"):
    if category == "none":
        return {"category": category, "reason": "", "quote": ""}
    return {"category": category, "reason": f'It says "{quote}".', "quote": quote}


def test_complete_fixture_match(capsys):
    samples = load_samples()
    assert [len(clauses) for _, clauses, _ in samples] == [34, 40]
    replies = []
    for _, clauses, expected in samples:
        for start in range(0, len(clauses), 10):
            reply = {}
            for clause in clauses[start : start + 10]:
                position = str(clause.position)
                # A fake response checks scoring, not actual model accuracy.
                quote = clause.text.strip().splitlines()[0]
                reply[position] = label(expected[position], quote)
            replies.append(json.dumps(reply))
    client = FakeClient(replies)
    assert measure(client, samples) is True
    output = capsys.readouterr().out
    assert "evaluated: 74" in output
    assert "correct: 74" in output
    assert "failed_clauses: 0" in output
    assert client.calls == 8


def test_counts_each_kind_of_mistake(capsys):
    clauses = split_clauses(
        "\n\n".join(f"{n}. Subscription renews automatically." for n in range(1, 5))
    )
    expected = {"1": "auto_renewal", "2": "auto_renewal", "3": "none", "4": "auto_renewal"}
    reply = {
        str(n): label(category)
        for n, category in enumerate(
            ["auto_renewal", "none", "auto_renewal", "unilateral_amendment"], start=1
        )
    }
    assert measure(FakeClient([json.dumps(reply)]), [("sample", clauses, expected)]) is False
    output = capsys.readouterr().out
    for line in [
        "evaluated: 4",
        "correct: 1",
        "missed: 1",
        "false_labels: 1",
        "wrong_categories: 1",
        "failed_clauses: 0",
        "25.0%",
    ]:
        assert line in output


def test_failed_batch_does_not_hide_later_results(capsys):
    clauses = split_clauses("\n\n".join(f"{n}. Ordinary text." for n in range(1, 12)))
    expected = {str(c.position): "none" for c in clauses}
    client = FakeClient([ModelTimeoutError(), json.dumps({"11": label("none")})])
    assert measure(client, [("sample", clauses, expected)]) is False
    output = capsys.readouterr().out
    assert "failed_clauses: 10" in output
    assert "evaluated: 1" in output
    assert "correct: 1" in output
    assert client.calls == 2


def test_all_failed_has_no_accuracy(capsys):
    clauses = split_clauses("1. Ordinary text.")
    client = FakeClient(["{}", "{}"])
    assert measure(client, [("sample", clauses, {"1": "none"})]) is False
    output = capsys.readouterr().out
    assert "evaluated: 0" in output
    assert "failed_clauses: 1" in output
    assert "Accuracy unavailable" in output
