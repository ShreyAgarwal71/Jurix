from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import error_response

MAX_DOCUMENT_REQUEST_BYTES = 21_000_000


class DocumentRequestLimitMiddleware:
    """Limit incoming bodies for POST /documents."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        if scope["type"] != "http" or scope["method"] != "POST" or scope["path"] != "/documents":
            await self.app(scope, receive, send)
            return

        headers = dict(scope["headers"])
        content_length = headers.get(b"content-length")

        if content_length is not None:
            try:
                declared_size = int(content_length)
            except ValueError:
                declared_size = -1

            if declared_size < 0:
                response = error_response(
                    400,
                    "invalid_content_length",
                    "The request has an invalid Content-Length header.",
                )
                await response(scope, receive, send)
                return

            if declared_size > MAX_DOCUMENT_REQUEST_BYTES:
                response = error_response(
                    413,
                    "document_request_too_large",
                    "The document request exceeds the 21 MB total limit.",
                )
                await response(scope, receive, send)
                return

        received_bytes = 0

        async def limited_receive() -> Message:
            nonlocal received_bytes

            message = await receive()

            if message["type"] == "http.request":
                received_bytes += len(message.get("body", b""))

                if received_bytes > MAX_DOCUMENT_REQUEST_BYTES:
                    raise HTTPException(
                        413,
                        detail="document_request_too_large",
                    )

            return message

        await self.app(scope, limited_receive, send)
