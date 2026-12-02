import pytest

from app.models.operation import Operation
from app.services.document_stages import stage_from_job

COUNTS = {"clause_count": 8, "explained_count": 2, "labelled_count": 3, "flagged_count": 1}


def test_new_document_is_ready_without_invented_job_or_progress():
    stage = stage_from_job(None, **COUNTS)
    assert stage.name == "ready"
    assert stage.job_id is None
    assert stage.completed is None and stage.total is None
    assert stage.model_dump()["labelled_count"] == 3


@pytest.mark.parametrize("status", ["queued", "running"])
@pytest.mark.parametrize(
    "operation,name,completed",
    [
        ("explain_document", "explaining", 2),
        ("classify_document", "labelling", 3),
    ],
)
def test_active_stages_use_persisted_counts(status, operation, name, completed):
    job = Operation(id="job", operation=operation, status=status, completed=7, total=99)
    stage = stage_from_job(job, **COUNTS)
    assert (stage.name, stage.completed, stage.total) == (name, completed, 8)
    assert stage.error is None and stage.retry_action is None


@pytest.mark.parametrize(
    "operation,action",
    [
        ("explain_document", "explain"),
        ("classify_document", "classify"),
    ],
)
def test_failed_stage_keeps_safe_error_and_resume_action(operation, action):
    error = {
        "code": "job_interrupted",
        "message": "Processing stopped. Try again.",
        "retryable": True,
    }
    stage = stage_from_job(
        Operation(id="job", operation=operation, status="failed", error=error), **COUNTS
    )
    assert stage.name == "failed"
    assert stage.retry_action == action
    assert stage.error.code == "job_interrupted"
    assert stage.labelled_count == 3


def test_law_lookup_phase_stays_labelling_when_all_labels_are_saved():
    stage = stage_from_job(
        Operation(id="job", operation="classify_document", status="running"),
        **{**COUNTS, "labelled_count": 8},
    )
    assert (stage.name, stage.completed, stage.total) == ("labelling", 8, 8)


def test_completed_job_has_ready_stage_without_active_progress():
    stage = stage_from_job(
        Operation(id="job", operation="classify_document", status="completed"), **COUNTS
    )
    assert stage.name == "ready"
    assert stage.job_id == "job"
    assert stage.completed is None and stage.total is None


@pytest.fixture
def db():
    from sqlalchemy.orm import Session

    from app.core.db import engine

    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()


def test_batch_stage_selection_counts_ownership_and_query_count(db):
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import event

    from app.services.classifications import pending_clauses, store_batch
    from app.services.document_stages import document_stages
    from tests.test_classification_storage import document, labels

    first, second = document(db, 3), document(db, 1)
    batch = pending_clauses(db, first.id)
    store_batch(db, first.id, batch, labels(batch), None)
    now = datetime.now(UTC)
    active = Operation(
        id="stage-active",
        user_id="test-classification-storage",
        resource_id=first.id,
        operation="classify_document",
        status="running",
        created_at=now - timedelta(days=1),
    )
    newer = Operation(
        id="stage-newer",
        user_id="test-classification-storage",
        resource_id=first.id,
        operation="explain_document",
        status="failed",
        created_at=now,
        error={"code": "job_interrupted", "message": "Stopped. Try again.", "retryable": True},
    )
    foreign = Operation(
        id="stage-foreign",
        user_id="someone-else",
        resource_id=second.id,
        operation="classify_document",
        status="running",
        created_at=now,
    )
    db.add_all([active, newer, foreign])
    db.commit()
    ids = [first.id, second.id]
    statements = []
    connection = db.connection()

    def record(*args):
        statements.append(args[2])

    event.listen(connection, "before_cursor_execute", record)
    try:
        stages = document_stages(db, "test-classification-storage", ids)
    finally:
        event.remove(connection, "before_cursor_execute", record)
    assert len(statements) == 2
    assert stages[first.id].job_id == active.id
    assert stages[first.id].labelled_count == 3
    assert stages[first.id].flagged_count == 1
    assert stages[second.id].name == "ready"
    active.status = "completed"
    db.flush()
    assert document_stages(db, "test-classification-storage", ids)[first.id].name == "failed"
    tie = Operation(
        id="stage-aa",
        user_id="test-classification-storage",
        resource_id=first.id,
        operation="classify_document",
        status="completed",
        created_at=now,
    )
    db.add(tie)
    db.flush()
    assert document_stages(db, "test-classification-storage", ids)[first.id].job_id == tie.id
    assert document_stages(db, "someone-else", ids) == {}
    assert document_stages(db, "test-classification-storage", []) == {}


def test_list_and_detail_expose_the_same_stage(db):
    from fastapi.testclient import TestClient

    from app.core.auth import require_research_user
    from app.core.db import get_db
    from app.main import app
    from tests.test_classification_storage import document

    doc = document(db, 2)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[require_research_user] = lambda: "test-classification-storage"
    try:
        with TestClient(app) as client:
            detail = client.get(f"/documents/{doc.id}")
            listing = client.get("/documents")
            assert detail.status_code == listing.status_code == 200
            listed = next(
                row for row in listing.json()["documents"] if row["document_id"] == doc.id
            )
            assert detail.json()["stage"] == listed["stage"]
            assert listed["stage"]["name"] == "ready"
            assert listed["stage"]["clause_count"] == 2
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(require_research_user, None)
