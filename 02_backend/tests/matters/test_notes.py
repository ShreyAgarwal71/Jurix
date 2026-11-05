from datetime import datetime


def setup_note(client):
    response = client.post(
        "/matters",
        json={"name": "Dispute"},
    )
    assert response.status_code == 201, response.text
    matter_id = response.json()["id"]

    created = client.post(
        f"/matters/{matter_id}/notes",
        json={"body": "Called the landlord."},
    )
    assert created.status_code == 201, created.text

    return matter_id, created.json()


def test_new_note_is_not_marked_as_edited(client):
    _, note = setup_note(client)

    # The matter page prints "Edited" whenever these two strings differ.
    assert note["created_at"] == note["updated_at"]


def test_editing_a_note_changes_its_body_and_updated_at(client):
    matter_id, note = setup_note(client)

    edited = client.patch(
        f"/matters/{matter_id}/notes/{note['id']}",
        json={"body": "Called the landlord again."},
    )
    assert edited.status_code == 200, edited.text

    saved = edited.json()
    assert saved["body"] == "Called the landlord again."
    assert saved["created_at"] == note["created_at"]

    created_at = datetime.fromisoformat(saved["created_at"])
    updated_at = datetime.fromisoformat(saved["updated_at"])
    assert updated_at > created_at
