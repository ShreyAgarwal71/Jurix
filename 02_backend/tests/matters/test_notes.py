from datetime import UTC, datetime, timedelta

import pytest

from app.core.auth import get_current_user
from app.main import app
from app.models.matter_note import MatterNote


def create_matter(client, name="Deposit dispute"):
    response = client.post("/matters", json={"name": name})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def create_note(client, matter_id, body="Called the landlord."):
    response = client.post(
        f"/matters/{matter_id}/notes",
        json={"body": body},
    )
    assert response.status_code == 201, response.text
    return response.json()


def instant(value):
    return datetime.fromisoformat(value)


def test_create_note_returns_saved_body_and_matching_initial_times(client):
    matter_id = create_matter(client)
    note = create_note(client, matter_id)

    assert note["id"]
    assert note["matter_id"] == matter_id
    assert note["body"] == "Called the landlord."
    assert note["created_at"] == note["updated_at"]
    assert instant(note["created_at"]).utcoffset() == timedelta(0)

    response = client.get(f"/matters/{matter_id}/notes")
    assert response.status_code == 200
    assert response.json() == [note]


def test_edit_changes_body_and_edited_time_without_changing_creation(
    client,
    matter_session,
):
    matter_id = create_matter(client)
    note = create_note(client, matter_id)

    old_time = datetime(2020, 1, 1, tzinfo=UTC)
    row = matter_session.get(MatterNote, note["id"])
    row.created_at = row.updated_at = old_time
    matter_session.flush()

    response = client.patch(
        f"/matters/{matter_id}/notes/{note['id']}",
        json={"body": "Called the landlord **again**."},
    )

    assert response.status_code == 200, response.text

    saved = response.json()
    assert saved["id"] == note["id"]
    assert saved["body"] == "Called the landlord **again**."
    assert instant(saved["created_at"]) == old_time
    assert instant(saved["updated_at"]) > old_time

    assert client.get(f"/matters/{matter_id}/notes").json() == [saved]


def test_delete_removes_note_and_returns_empty_response(client, matter_session):
    matter_id = create_matter(client)
    note = create_note(client, matter_id)

    response = client.delete(
        f"/matters/{matter_id}/notes/{note['id']}"
    )

    assert response.status_code == 204
    assert response.content == b""
    assert client.get(f"/matters/{matter_id}/notes").json() == []
    assert matter_session.get(MatterNote, note["id"]) is None


def test_list_is_newest_first_and_editing_does_not_reorder(
    client,
    matter_session,
):
    matter_id = create_matter(client)

    notes = [
        create_note(client, matter_id, body)
        for body in ["First", "Second", "Third"]
    ]

    start = datetime(2020, 1, 1, tzinfo=UTC)

    for index, note in enumerate(notes):
        row = matter_session.get(MatterNote, note["id"])
        row.created_at = row.updated_at = start + timedelta(days=index)

    matter_session.flush()

    expected = [note["id"] for note in reversed(notes)]

    response = client.get(f"/matters/{matter_id}/notes")

    assert response.status_code == 200
    assert [note["id"] for note in response.json()] == expected

    response = client.patch(
        f"/matters/{matter_id}/notes/{notes[0]['id']}",
        json={"body": "First, edited most recently"},
    )

    assert response.status_code == 200

    response = client.get(f"/matters/{matter_id}/notes")
    assert [note["id"] for note in response.json()] == expected


@pytest.mark.parametrize("method", ["get", "post", "patch", "delete"])
def test_other_users_notes_are_hidden_and_unchanged(client, users, method):
    matter_id = create_matter(client)
    note = create_note(client, matter_id, "Private owner note")

    app.dependency_overrides[get_current_user] = lambda: users[1]

    suffix = (
        f"/{note['id']}"
        if method in {"patch", "delete"}
        else ""
    )
    kwargs = (
        {"json": {"body": "Unauthorized change"}}
        if method in {"post", "patch"}
        else {}
    )

    response = getattr(client, method)(
        f"/matters/{matter_id}/notes{suffix}",
        **kwargs,
    )
    missing = getattr(client, method)(
        f"/matters/missing-matter/notes{suffix}",
        **kwargs,
    )

    assert response.status_code == missing.status_code == 404
    assert response.json()["error"] == missing.json()["error"]
    assert "Private owner note" not in response.text

    app.dependency_overrides[get_current_user] = lambda: users[0]

    assert client.get(f"/matters/{matter_id}/notes").json() == [note]


@pytest.mark.parametrize("method", ["patch", "delete"])
def test_note_cannot_be_accessed_through_another_owned_matter(client, method):
    first = create_matter(client, "First matter")
    second = create_matter(client, "Second matter")
    note = create_note(client, first)

    kwargs = (
        {"json": {"body": "Wrong matter"}}
        if method == "patch"
        else {}
    )

    response = getattr(client, method)(
        f"/matters/{second}/notes/{note['id']}",
        **kwargs,
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "matter_note_not_found"
    assert client.get(f"/matters/{first}/notes").json() == [note]
    assert client.get(f"/matters/{second}/notes").json() == []


@pytest.mark.parametrize("method", ["patch", "delete"])
def test_missing_note_returns_404(client, method):
    matter_id = create_matter(client)

    kwargs = (
        {"json": {"body": "Replacement"}}
        if method == "patch"
        else {}
    )

    response = getattr(client, method)(
        f"/matters/{matter_id}/notes/missing-note",
        **kwargs,
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "matter_note_not_found"


def test_markdown_and_html_are_preserved_as_text(client):
    matter_id = create_matter(client)

    body = (
        "**Bold** and *italic*\n\n- One\n- Two\n\n"
        "[Evidence](https://example.com/evidence)\n"
        "<script>window.noteExecuted = true</script>\n"
        '<img src="x" onerror="alert(1)">'
    )

    note = create_note(client, matter_id, body)

    assert note["body"] == body
    assert client.get(
        f"/matters/{matter_id}/notes"
    ).json()[0]["body"] == body

    edited_body = body + "\n<div>Still literal HTML</div>"

    response = client.patch(
        f"/matters/{matter_id}/notes/{note['id']}",
        json={"body": edited_body},
    )

    assert response.status_code == 200
    assert response.json()["body"] == edited_body
    assert client.get(
        f"/matters/{matter_id}/notes"
    ).json()[0]["body"] == edited_body


@pytest.mark.parametrize(
    "body",
    [
        pytest.param("", id="empty-body"),
        pytest.param(None, id="null-body"),
        pytest.param("x" * 100001, id="body-too-long"),
    ],
)
def test_invalid_body_is_rejected_without_creating_note(client, body):
    matter_id = create_matter(client)

    response = client.post(
        f"/matters/{matter_id}/notes",
        json={"body": body},
    )

    assert response.status_code == 422
    assert client.get(f"/matters/{matter_id}/notes").json() == []
