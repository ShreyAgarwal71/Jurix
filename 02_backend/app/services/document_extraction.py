from io import BytesIO
from zipfile import BadZipFile, ZipFile

from docx import Document as WordDocument
from docx.opc.exceptions import OpcError
from docx.table import Table
from docx.text.paragraph import Paragraph
from fastapi import HTTPException
from lxml.etree import XMLSyntaxError
from pdfminer.pdfexceptions import PDFException
from pypdf import PdfReader
from pypdf.errors import PyPdfError

from app.services.document_layout import ExtractedDocument, extract_pdf_layout

MAX_DOCX_EXPANDED_BYTES = 100_000_000


def extract_txt(content: bytes) -> str:
    """Decode a UTF-8 text file, allowing a leading BOM."""
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(
            status_code=422,
            detail="document_unreadable",
        ) from None


def extract_pdf_document(content: bytes) -> ExtractedDocument:
    """Preserve visual line/paragraph spacing without attempting OCR."""
    try:
        reader = PdfReader(BytesIO(content))

        if reader.is_encrypted:
            raise HTTPException(
                status_code=422,
                detail="document_unreadable",
            )

        return extract_pdf_layout(content)
    except HTTPException:
        raise
    except (PyPdfError, PDFException, ValueError, EOFError, OSError):
        raise HTTPException(
            status_code=422,
            detail="document_unreadable",
        ) from None


def extract_docx(content: bytes) -> str:
    """Extract paragraphs and tables in document order."""
    try:
        with ZipFile(BytesIO(content)) as archive:
            expanded_size = sum(entry.file_size for entry in archive.infolist())

            if expanded_size > MAX_DOCX_EXPANDED_BYTES:
                raise HTTPException(
                    status_code=422,
                    detail="document_unreadable",
                )

            if "word/document.xml" not in archive.namelist():
                raise HTTPException(
                    status_code=415,
                    detail="unsupported_file_type",
                )

        document = WordDocument(BytesIO(content))
        blocks = []

        for block in document.iter_inner_content():
            if isinstance(block, Table):
                for row in block.rows:
                    blocks.append("\t".join(cell.text for cell in row.cells))
            elif isinstance(block, Paragraph):
                blocks.append(block.text)

        return "\n".join(blocks)
    except HTTPException:
        raise
    except (BadZipFile, OpcError, XMLSyntaxError, KeyError, ValueError):
        raise HTTPException(
            status_code=422,
            detail="document_unreadable",
        ) from None


def extract_pdf(content: bytes) -> str:
    """Compatibility helper for callers needing only canonical PDF text."""
    return extract_pdf_document(content).text
