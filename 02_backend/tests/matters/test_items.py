from sqlalchemy import func, select

from app.core.auth import get_current_user
from app.main import app
from app.models.answer import Answer
from app.models.documents import Document
from app.models.matter_item import MatterItem


def setup_item(client, matter_session, users):
    response = client.post(
        "/matters",
        json={"name": "Dispute"},
    )
    assert response.status_code == 201, response.text
    matter_id = response.json()["id"]

    answer = Answer(
        user_id=users[0].clerk_user_id,
        query_id="query",
        retrieval_id="retrieval",
        facts_revision=1,
        status="answered",
        sentences=[],
        word_count=0,
    )

    matter_session.add(answer)
    matter_session.flush()

    return matter_id, answer


def test_add_repeat_list_and_remove_preserves_original(
    client,
    matter_session,
    users,
):
    matter_id, answer = setup_item(
        client,
        matter_session,
        users,
    )

    path = f"/matters/{matter_id}/items"
    payload = {
        "item_type": "answer",
        "item_id": answer.id,
    }

    first = client.post(path, json=payload)
    assert first.status_code == 200, first.text

    repeated = client.post(path, json=payload)
    assert repeated.status_code == 200
    assert repeated.json() == first.json()

    count = matter_session.scalar(
        select(func.count()).select_from(MatterItem).where(MatterItem.matter_id == matter_id)
    )
    assert count == 1

    listed = client.get(path)

    assert listed.status_code == 200
    assert listed.json() == [first.json()]
    assert listed.json()[0]["title"] == "Research answer"
    assert listed.json()[0]["href"] == ("/research/answer?retrieval_id=retrieval")

    removed = client.delete(
        path + "/" + first.json()["id"],
    )

    assert removed.status_code == 204
    assert client.get(path).json() == []

    # Query the database directly to prove the original remains.
    assert matter_session.scalar(select(Answer.id).where(Answer.id == answer.id)) == answer.id


def test_other_users_matter_is_hidden_for_every_operation(
    client,
    matter_session,
    users,
):
    matter_id, answer = setup_item(
        client,
        matter_session,
        users,
    )

    path = f"/matters/{matter_id}/items"
    payload = {
        "item_type": "answer",
        "item_id": answer.id,
    }

    response = client.post(path, json=payload)
    assert response.status_code == 200
    added = response.json()

    app.dependency_overrides[get_current_user] = lambda: users[1]

    assert client.get(path).status_code == 404
    assert client.post(path, json=payload).status_code == 404
    assert (
        client.delete(
            path + "/" + added["id"],
        ).status_code
        == 404
    )

    app.dependency_overrides[get_current_user] = lambda: users[0]

    # Unauthorized removal must leave the saved item intact.
    assert len(client.get(path).json()) == 1


def test_cannot_save_another_users_answer(
    client,
    matter_session,
    users,
):
    matter_id, answer = setup_item(
        client,
        matter_session,
        users,
    )

    answer.user_id = users[1].clerk_user_id
    matter_session.flush()

    response = client.post(
        f"/matters/{matter_id}/items",
        json={
            "item_type": "answer",
            "item_id": answer.id,
        },
    )

    assert response.status_code == 404


def test_delete_is_scoped_to_the_matter(
    client,
    matter_session,
    users,
):
    matter_id, answer = setup_item(
        client,
        matter_session,
        users,
    )

    path = f"/matters/{matter_id}/items"

    response = client.post(
        path,
        json={
            "item_type": "answer",
            "item_id": answer.id,
        },
    )
    assert response.status_code == 200
    added = response.json()

    other_response = client.post(
        "/matters",
        json={"name": "Other"},
    )
    assert other_response.status_code == 201
    other_id = other_response.json()["id"]

    # Even the owner cannot remove an association through
    # a different matter's URL.
    assert (
        client.delete(
            f"/matters/{other_id}/items/{added['id']}",
        ).status_code
        == 404
    )

    assert len(client.get(path).json()) == 1


def test_statute_reference_resolves_and_removal_keeps_corpus(
    client,
    matter_session,
    users,
):
    from app.models.corpus_run import CorpusRun
    from app.models.statute_chunk import StatuteChunk

    matter_id, _ = setup_item(
        client,
        matter_session,
        users,
    )

    run = CorpusRun(
        corpus_type="statute",
        source_name="matter-tests",
        status="succeeded",
    )
    matter_session.add(run)
    matter_session.flush()

    # No real embedding is needed: this tests saving references,
    # not vector retrieval.
    source = StatuteChunk(
        jurisdiction="US-IN",
        external_id="matter-test-statute",
        citation="Ind. Code test",
        title="Security deposits",
        chunk_index=0,
        text="Sample law",
        embedding=[0.0] * 384,
        source_url="https://example.test/law",
        corpus_run_id=run.id,
        code_title="1",
        title_name="Sample",
        section="1",
    )
    matter_session.add(source)
    matter_session.flush()

    path = f"/matters/{matter_id}/items"

    first = client.post(
        path,
        json={
            "item_type": "statute",
            "item_id": str(source.id),
        },
    )
    assert first.status_code == 200, first.text

    # Alternate spelling of the same numeric ID stays a duplicate.
    repeated = client.post(
        path,
        json={
            "item_type": "statute",
            "item_id": "0" + str(source.id),
        },
    )
    assert repeated.status_code == 200
    assert repeated.json()["id"] == first.json()["id"]

    listed = client.get(path)
    assert listed.status_code == 200

    item = listed.json()[0]
    assert item["citation"] == source.citation
    assert item["title"] == source.title
    assert item["href"] == f"/sources/{source.id}"

    assert (
        client.delete(
            path + "/" + item["id"],
        ).status_code
        == 204
    )

    assert (
        matter_session.scalar(
            select(StatuteChunk.id).where(
                StatuteChunk.id == source.id,
            )
        )
        == source.id
    )

    # A statute ID cannot be saved as a case.
    assert (
        client.post(
            path,
            json={
                "item_type": "case",
                "item_id": str(source.id),
            },
        ).status_code
        == 404
    )

    assert (
        client.post(
            path,
            json={
                "item_type": "statute",
                "item_id": "-1",
            },
        ).status_code
        == 422
    )


def add_document(matter_session, owner):
    text = "Rent is due on the first of each month."
    document = Document(
        user_id=owner.clerk_user_id,
        title="Lease agreement",
        kind="paste",
        format="text",
        text=text,
        character_count=len(text),
        status="ready",
    )

    matter_session.add(document)
    matter_session.flush()

    return document


def test_document_reference_resolves_and_removal_keeps_document(
    client,
    matter_session,
    users,
):
    matter_id, _ = setup_item(
        client,
        matter_session,
        users,
    )
    document = add_document(matter_session, users[0])

    path = f"/matters/{matter_id}/items"
    payload = {
        "item_type": "document",
        "item_id": document.id,
    }

    first = client.post(path, json=payload)
    assert first.status_code == 200, first.text

    item = first.json()
    assert item["item_type"] == "document"
    assert item["item_id"] == document.id
    assert item["title"] == document.title
    assert item["citation"] is None
    assert item["href"] == f"/documents/{document.id}"

    repeated = client.post(path, json=payload)
    assert repeated.status_code == 200
    assert repeated.json()["id"] == item["id"]

    listed = client.get(path)
    assert listed.status_code == 200
    assert listed.json() == [item]

    assert client.delete(path + "/" + item["id"]).status_code == 204
    assert client.get(path).json() == []

    # Removing the item leaves the document itself in place.
    opened = client.get(f"/documents/{document.id}")
    assert opened.status_code == 200
    assert opened.json()["title"] == document.title


def test_cannot_save_another_users_or_an_unknown_document(
    client,
    matter_session,
    users,
):
    matter_id, _ = setup_item(
        client,
        matter_session,
        users,
    )
    document = add_document(matter_session, users[1])

    path = f"/matters/{matter_id}/items"

    foreign = client.post(
        path,
        json={
            "item_type": "document",
            "item_id": document.id,
        },
    )
    unknown = client.post(
        path,
        json={
            "item_type": "document",
            "item_id": "nonexistent",
        },
    )

    # Another user's document looks exactly like a missing one.
    assert foreign.status_code == unknown.status_code == 404
    assert foreign.json()["error"] == unknown.json()["error"]
    assert client.get(path).json() == []
    assert foreign.json()["error"]["code"] == "matter_item_source_not_found"


def test_document_rename_updates_matter_preview_and_delete_removes_only_its_link(
    client,
    matter_session,
    users,
):
    matter_id, _ = setup_item(client, matter_session, users)
    document = add_document(matter_session, users[0])
    other = add_document(matter_session, users[1])
    document_id, other_id = document.id, other.id
    path = f"/matters/{matter_id}/items"
    assert (
        client.post(path, json={"item_type": "document", "item_id": document_id}).status_code == 200
    )
    renamed = client.patch(f"/documents/{document_id}", json={"title": "Updated matter document"})
    assert renamed.status_code == 200
    assert client.get(path).json()[0]["title"] == "Updated matter document"
    assert client.delete(f"/documents/{document_id}").status_code == 204
    assert client.get(path).json() == []
    assert client.get(f"/matters/{matter_id}").status_code == 200
    assert matter_session.get(Document, other_id) is not None
