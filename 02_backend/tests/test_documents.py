"""T-67: HTTP upload, extraction, limit and ownership checks.

Only the container boundary is replaced: actual PDF/DOCX/TXT parsers run on
synthetic files. Database changes are contained in a rolled-back transaction.
"""

from datetime import UTC, datetime, timedelta
from io import BytesIO
from uuid import uuid4
from zipfile import ZipFile

import pytest
from docx import Document as WordDocument
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.auth import require_research_user
from app.core.db import engine, get_db
from app.main import app
from app.models.clause import Clause
from app.models.documents import Document
from app.services import documents
from app.services.document_extraction import extract_docx, extract_pdf_document, extract_txt
from app.services.document_layout import ExtractedDocument


@pytest.fixture
def db():
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
                yield session
        finally:
            transaction.rollback()


@pytest.fixture
def owner():
    return "upload-test-" + uuid4().hex


@pytest.fixture
def client(db, owner, monkeypatch):
    original = dict(app.dependency_overrides)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[require_research_user] = lambda: owner
    parsers = {"pdf": extract_pdf_document, "docx": extract_docx, "txt": extract_txt}
    monkeypatch.setattr(
        documents,
        "extract_document_with_timeout",
        lambda content, fmt: (
            parsers[fmt](content) if fmt == "pdf" else ExtractedDocument(text=parsers[fmt](content))
        ),
    )
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(original)


def pdf_bytes(*, text=True, encrypted=False):
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    if text:
        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        page[NameObject("/Resources")] = DictionaryObject(
            {
                NameObject("/Font"): DictionaryObject(
                    {NameObject("/F1"): writer._add_object(font)}
                ),
            }
        )
        stream = DecodedStreamObject()
        stream.set_data(b"BT /F1 12 Tf 72 720 Td (Rent is due monthly.) Tj ET")
        page[NameObject("/Contents")] = writer._add_object(stream)
    if encrypted:
        writer.encrypt("fixture-password")
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def docx_bytes():
    document = WordDocument()
    document.add_paragraph("1. Rent")
    document.add_paragraph("Rent is due monthly.")
    document.add_table(rows=1, cols=1).cell(0, 0).text = "Table terms."
    document.add_paragraph("Final terms.")
    output = BytesIO()
    document.save(output)
    return output.getvalue()


def counts(db):
    return tuple(db.scalar(select(func.count()).select_from(model)) for model in (Document, Clause))


def assert_rejected(client, db, *, status, code, request):
    before = counts(db)
    response = client.post("/documents", **request)
    assert response.status_code == status, response.text
    error = response.json()["error"]
    assert error["code"] == code
    assert isinstance(error["details"], list)
    assert counts(db) == before
    return response


@pytest.mark.parametrize("fmt", ["pdf", "docx", "txt"])
def test_supported_formats_extract_store_and_reopen(client, db, owner, fmt):
    content = {
        "pdf": pdf_bytes(),
        "docx": docx_bytes(),
        "txt": b"\xef\xbb\xbfRent is due monthly.\r\n",
    }[fmt]
    response = client.post("/documents", files={"file": (f"lease.{fmt}", content)})
    assert response.status_code == 201, response.text
    body = response.json()
    assert "Rent is due monthly." in body["text"]
    assert body["kind"] == "upload" and body["format"] == fmt
    assert body["size_bytes"] == len(content)
    assert body["character_count"] == len(body["text"])
    assert "\r" not in body["text"] and not body["text"].startswith("\ufeff")
    assert body["clause_count"] == len(body["clauses"]) > 0
    assert "".join(c["text"] for c in body["clauses"]) == body["text"]
    stored = db.get(Document, body["document_id"])
    assert stored.user_id == owner
    if fmt == "pdf":
        assert stored.extraction_layout["version"] == "pdf_geometry_v1"
        assert stored.extraction_layout["lines"][0]["page"] == 1
        assert stored.extraction_layout["lines"][0]["size"] > 0
    assert client.get("/documents/" + body["document_id"]).json() == body
    if fmt == "docx":
        assert body["text"].index("Table terms.") < body["text"].index("Final terms.")


def test_file_size_limit_names_limit_and_stores_nothing(client, db):
    response = assert_rejected(
        client,
        db,
        status=413,
        code="file_too_large",
        request={"files": {"file": ("large.txt", b"x" * 20_000_001)}},
    )
    assert "20 MB" in response.json()["error"]["message"]


@pytest.mark.parametrize(
    "text",
    ["x" * 100_001, "x\r\n" * 33_334],
    ids=["over-limit-plain", "over-limit-crlf"],
)
def test_paste_limit_checked_before_normalization(client, db, text):
    response = assert_rejected(
        client, db, status=422, code="paste_too_long", request={"json": {"text": text}}
    )
    assert "100,000" in response.json()["error"]["message"]


def test_paste_accepts_exact_character_limit_and_unicode(client):
    text = "🏠" * 100_000
    response = client.post("/documents", json={"text": text})
    assert response.status_code == 201
    assert response.json()["character_count"] == 100_000
    assert response.json()["text"] == text


@pytest.mark.parametrize("text", ["", " \n\t", "\ufeff"])
def test_blank_paste_is_rejected_without_storage(client, db, text):
    assert_rejected(client, db, status=422, code="empty_document", request={"json": {"text": text}})


@pytest.mark.parametrize(
    "filename,content,status,code",
    [
        ("image.png", b"image", 415, "unsupported_file_type"),
        ("pretend.pdf", b"plain text", 415, "unsupported_file_type"),
        ("pretend.txt", b"%PDF-1.7\n", 415, "unsupported_file_type"),
        ("broken.pdf", b"%PDF-1.7\ninvalid", 422, "document_unreadable"),
        ("broken.docx", b"PK\x03\x04invalid", 422, "document_unreadable"),
        ("invalid.txt", b"\xff", 422, "document_unreadable"),
        ("empty.txt", b"", 422, "empty_document"),
        ("blank.txt", b"  \n", 422, "no_readable_text"),
        ("null.txt", b"private\x00text", 422, "document_unreadable"),
    ],
)
def test_invalid_uploads_store_nothing(client, db, filename, content, status, code):
    assert_rejected(
        client, db, status=status, code=code, request={"files": {"file": (filename, content)}}
    )


def test_textless_pdf_explains_why_it_cannot_be_read(client, db):
    response = assert_rejected(
        client,
        db,
        status=422,
        code="no_readable_text",
        request={"files": {"file": ("scan.pdf", pdf_bytes(text=False))}},
    )
    assert (
        response.json()["error"]["message"]
        == "No readable text was found in this file. Choose a file with selectable text or paste its text."
    )


def test_encrypted_pdf_is_rejected(client, db):
    assert_rejected(
        client,
        db,
        status=422,
        code="document_unreadable",
        request={"files": {"file": ("locked.pdf", pdf_bytes(encrypted=True))}},
    )


def test_zip_without_word_content_is_not_a_docx(client, db):
    output = BytesIO()
    with ZipFile(output, "w") as archive:
        archive.writestr("other.txt", "Not a Word document")
    assert_rejected(
        client,
        db,
        status=415,
        code="unsupported_file_type",
        request={"files": {"file": ("archive.docx", output.getvalue())}},
    )


def test_foreign_document_get_and_cursor_do_not_disclose_it(client, owner):
    created = client.post("/documents", json={"text": "Private lease terms."}).json()
    app.dependency_overrides[require_research_user] = lambda: owner + "-other"
    inaccessible = client.get("/documents/" + created["document_id"])
    absent = client.get("/documents/nonexistent")
    assert inaccessible.status_code == absent.status_code == 404
    assert inaccessible.json()["error"] == absent.json()["error"]
    assert client.get("/documents").json()["documents"] == []
    bad_cursor = client.get("/documents", params={"cursor": created["document_id"]})
    assert bad_cursor.status_code == 422
    assert bad_cursor.json()["error"]["code"] == "invalid_cursor"


def test_pagination_orders_ties_and_returns_metadata_only(client, db):
    ids = [
        client.post("/documents", json={"text": "1. Rent\nTerms."}).json()["document_id"]
        for _ in range(4)
    ]
    base = datetime(2026, 1, 1, tzinfo=UTC)
    for i, document_id in enumerate(ids):
        db.get(Document, document_id).created_at = base + timedelta(days=i // 2)
    db.commit()
    expected = sorted(ids[2:]) + sorted(ids[:2])
    found = []
    cursor = None
    for _ in range(4):
        params = {"limit": 1}
        if cursor:
            params["cursor"] = cursor
        response = client.get("/documents", params=params)
        assert response.status_code == 200
        body = response.json()
        assert len(body["documents"]) == 1
        summary = body["documents"][0]
        assert "text" not in summary and "clauses" not in summary
        assert summary["clause_count"] == 1
        found.append(summary["document_id"])
        cursor = body["next_cursor"]
    assert found == expected and cursor is None


@pytest.mark.parametrize("limit", [0, 101, "not-a-number"])
def test_invalid_list_limit(client, limit):
    assert client.get("/documents", params={"limit": limit}).status_code == 422


def test_invalid_title_and_duplicate_form_fields_are_rejected(client, db):
    assert_rejected(
        client,
        db,
        status=422,
        code="validation_error",
        request={"files": {"file": ("lease.txt", b"Terms")}, "data": {"title": " "}},
    )
    assert_rejected(
        client,
        db,
        status=422,
        code="invalid_document_form",
        request={"files": [("file", ("a.txt", b"A")), ("file", ("b.txt", b"B"))]},
    )


def test_unauthenticated_access_is_rejected(client):
    app.dependency_overrides.pop(require_research_user)
    assert client.get("/documents").status_code == 401
    assert client.post("/documents", json={"text": "Terms"}).status_code == 401
    assert client.get("/documents/nonexistent").status_code == 401
