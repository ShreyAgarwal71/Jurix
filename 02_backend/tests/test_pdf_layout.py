"""Synthetic PDF regression: visual paragraph gaps must survive extraction."""

from io import BytesIO

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.services.clause_splitting import split_clauses
from app.services.document_extraction import extract_pdf_document


def test_pdf_layout_preserves_gaps_and_unnumbered_section_titles():
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})}
    )
    stream = DecodedStreamObject()
    stream.set_data(
        b"\n".join(
            [
                b"BT /F1 18 Tf 72 720 Td (User Accounts) Tj ET",
                b"BT /F1 12 Tf 72 680 Td (Provide accurate account details.) Tj ET",
                b"BT /F1 18 Tf 72 620 Td (Termination) Tj ET",
                b"BT /F1 12 Tf 72 580 Td (Access may end.) Tj ET",
            ]
        )
    )
    page[NameObject("/Contents")] = writer._add_object(stream)
    output = BytesIO()
    writer.write(output)
    extracted = extract_pdf_document(output.getvalue())
    text = extracted.text
    assert "\n\n" in text
    clauses = split_clauses(text, extracted.layout.model_dump())
    assert [c.heading for c in clauses] == ["User Accounts", "Termination"]
    assert "Provide accurate account details." in clauses[0].text
    assert "Access may end." in clauses[1].text
    assert "".join(c.text for c in clauses) == text
