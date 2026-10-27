import json
import logging
import re

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.services.advice_check import check_payload

logger = logging.getLogger(__name__)

# (method, path, AI-written fields to scan). Verbatim source text is never listed here.
COVERED = [
    ("POST", re.compile(r"^/intake/[^/]+/answer$"), ("answer",)),
    ("POST", re.compile(r"^/advice-check/preview$"), ("answer",)),
    ("POST", re.compile(r"^/research/generate$"), ("sentences[].text",)),
    # T-86: a stored answer, a legacy one included, comes out through GET /answers/{answer_id}.
    ("GET", re.compile(r"^/answers/[^/]+$"), ("sentences[].text",)),
]


def _flagged_error(rules: list[str]) -> dict:
    return {
        "error": {
            "code": "advice_language_detected",
            "message": "This answer was flagged for advice-style wording and held back.",
            "rules": rules,
        }
    }


class AdviceLanguageMiddleware(BaseHTTPMiddleware):
    """Checks AI-written fields of covered responses for directive phrasing.

    Clean answer:   returned byte for byte; only an X-Advice-Check: clean header is added.
    Flagged answer: held back. The caller gets a 502 with error.code "advice_language_detected"
                    and error.rules in the {"error": {...}} shape the frontend's apiRequest reads.
    """

    def __init__(self, app, covered=COVERED):
        super().__init__(app)
        self.covered = covered

    def _fields_for(self, request: Request):
        for method, pattern, fields in self.covered:
            if request.method == method and pattern.match(request.url.path):
                return fields
        return None

    async def dispatch(self, request: Request, call_next):
        fields = self._fields_for(request)
        response = await call_next(request)
        if (
            fields is None
            or response.status_code != 200
            or "application/json" not in response.headers.get("content-type", "")
        ):
            return response

        body = b"".join([chunk async for chunk in response.body_iterator])
        headers = {k: v for k, v in response.headers.items() if k.lower() != "content-length"}
        try:
            payload = json.loads(body)
        except ValueError:
            payload = None
        if not isinstance(payload, dict):
            return Response(content=body, status_code=response.status_code, headers=headers)

        flags = check_payload(payload, fields)
        if not flags:
            headers["X-Advice-Check"] = "clean"
            return Response(content=body, status_code=200, headers=headers)

        rules = sorted({f.rule for f in flags})
        # Rule names only: the phrases come from text that may echo the user's situation.
        logger.warning("advice language held back on %s: %s", request.url.path, rules)
        return JSONResponse(
            status_code=502, content=_flagged_error(rules), headers={"X-Advice-Check": "flagged"}
        )
