import json
import sys

from fastapi import HTTPException

from app.services.document_extraction import (
    extract_docx,
    extract_pdf_document,
    extract_txt,
)

MAX_WORKER_OUTPUT_BYTES = 40_000_000


def main() -> None:
    file_format = sys.argv[1]
    content = sys.stdin.buffer.read()

    extractors = {
        "pdf": extract_pdf_document,
        "docx": extract_docx,
        "txt": extract_txt,
    }

    try:
        extracted = extractors[file_format](content)
        result = extracted.model_dump() if file_format == "pdf" else {"text": extracted}
    except HTTPException as exc:
        result = {
            "error": {
                "status": exc.status_code,
                "code": exc.detail,
            }
        }

    output = json.dumps(result, ensure_ascii=False).encode("utf-8")

    if len(output) > MAX_WORKER_OUTPUT_BYTES:
        output = json.dumps(
            {
                "error": {
                    "status": 422,
                    "code": "document_unreadable",
                }
            }
        ).encode("utf-8")

    sys.stdout.buffer.write(output)


if __name__ == "__main__":
    main()
