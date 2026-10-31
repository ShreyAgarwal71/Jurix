from contextlib import nullcontext

import pytest

from app.services import backfill_clauses


@pytest.mark.parametrize("apply,failed,expected", [(False, 0, 0), (True, 0, 0), (True, 1, 1)])
def test_cli_defaults_to_preview_and_returns_failure_status(
    monkeypatch, capsys, apply, failed, expected
):
    session = object()
    monkeypatch.setattr(backfill_clauses, "SessionLocal", lambda: nullcontext(session))
    calls = []

    def run(db, **kwargs):
        assert db is session
        calls.append(kwargs)
        return {
            "candidates": 1,
            "processed": int(apply),
            "created_clauses": 0,
            "skipped": 0,
            "failed": failed,
        }

    monkeypatch.setattr(backfill_clauses, "run_backfill", run)
    monkeypatch.setattr(
        "sys.argv",
        ["backfill"]
        + (["--apply"] if apply else [])
        + ["--document-id", "fixture", "--batch-size", "1"],
    )
    assert backfill_clauses.main() == expected
    assert calls == [{"apply": apply, "batch_size": 1, "document_ids": ["fixture"]}]
    output = capsys.readouterr().out
    assert ("Mode: apply" if apply else "no changes made") in output


@pytest.mark.parametrize("size", ["0", "1001"])
def test_cli_rejects_invalid_batch_size(monkeypatch, size):
    monkeypatch.setattr("sys.argv", ["backfill", "--batch-size", size])
    with pytest.raises(SystemExit) as error:
        backfill_clauses.main()
    assert error.value.code == 2
