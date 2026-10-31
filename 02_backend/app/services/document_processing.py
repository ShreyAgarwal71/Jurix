import json
import logging
import subprocess
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError

from app.services.document_layout import ExtractedDocument

EXTRACTION_TIMEOUT_SECONDS = 15

EXPECTED_WORKER_ERRORS = {
    (415, "unsupported_file_type"),
    (422, "document_unreadable"),
}

WORKER_IMAGE = "jurix-document-worker:dev"
DOCKER_SETUP_TIMEOUT_SECONDS = 10
DOCKER_CLEANUP_TIMEOUT_SECONDS = 5

logger = logging.getLogger(__name__)


def run_extraction_container(
    content: bytes,
    file_format: str,
) -> subprocess.CompletedProcess[bytes]:
    """Run a single extraction in a memory-limited container."""
    container_name = f"jurix-extract-{uuid4().hex}"

    try:
        created = subprocess.run(
            [
                "docker",
                "create",
                "--pull=never",
                "--name",
                container_name,
                "--interactive",
                "--memory=512m",
                "--memory-swap=512m",
                "--network=none",
                "--read-only",
                "--cap-drop=ALL",
                "--security-opt=no-new-privileges",
                "--pids-limit=64",
                WORKER_IMAGE,
                file_format,
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=DOCKER_SETUP_TIMEOUT_SECONDS,
            check=False,
        )

        if created.returncode != 0:
            raise HTTPException(
                503,
                detail="document_worker_unavailable",
            )

        return subprocess.run(
            [
                "docker",
                "start",
                "--attach",
                "--interactive",
                container_name,
            ],
            input=content,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=EXTRACTION_TIMEOUT_SECONDS,
            check=False,
        )

    except FileNotFoundError:
        raise HTTPException(
            503,
            detail="document_worker_unavailable",
        ) from None

    except subprocess.TimeoutExpired as exc:
        if exc.cmd[1] == "start":
            raise HTTPException(
                422,
                detail="document_extraction_timeout",
            ) from None

        raise HTTPException(
            503,
            detail="document_worker_unavailable",
        ) from None

    finally:
        try:
            cleanup = subprocess.run(
                ["docker", "rm", "--force", container_name],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=DOCKER_CLEANUP_TIMEOUT_SECONDS,
                check=False,
            )

            if cleanup.returncode != 0:
                logger.warning(
                    "Could not confirm extraction container cleanup: %s",
                    container_name,
                )

        except (OSError, subprocess.TimeoutExpired):
            logger.warning(
                "Could not complete extraction container cleanup: %s",
                container_name,
            )


def extract_document_with_timeout(
    content: bytes,
    file_format: str,
) -> ExtractedDocument:
    """Run extraction in a process that can be stopped."""
    if file_format not in {"pdf", "docx", "txt"}:
        raise HTTPException(415, detail="unsupported_file_type")

    result = run_extraction_container(content, file_format)

    if result.returncode != 0:
        raise HTTPException(
            422,
            detail="document_unreadable",
        )

    try:
        payload = json.loads(result.stdout)
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise HTTPException(
            500,
            detail="document_processing_failed",
        ) from None

    if not isinstance(payload, dict):
        raise HTTPException(500, detail="document_processing_failed")

    if isinstance(payload.get("text"), str):
        try:
            return ExtractedDocument.model_validate(payload)
        except ValidationError:
            raise HTTPException(500, detail="document_processing_failed") from None

    error = payload.get("error")

    if isinstance(error, dict):
        status = error.get("status")
        code = error.get("code")

        if (
            isinstance(status, int)
            and isinstance(code, str)
            and (status, code) in EXPECTED_WORKER_ERRORS
        ):
            raise HTTPException(status, detail=code)

    raise HTTPException(500, detail="document_processing_failed")


def extract_with_timeout(content: bytes, file_format: str) -> str:
    """Compatibility wrapper for text-only callers."""
    return extract_document_with_timeout(content, file_format).text
