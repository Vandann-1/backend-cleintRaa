import uuid
from contextvars import ContextVar

request_id_ctx: ContextVar[str] = ContextVar("request_id", default="-")


class RequestIDMiddleware:
    """Attach an X-Request-ID correlation header to every HTTP request and response."""

    HEADER_NAME = "X-Request-ID"

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        incoming = request.headers.get(self.HEADER_NAME, "").strip()
        request_id = incoming[:64] if incoming else str(uuid.uuid4())
        request.request_id = request_id

        token = request_id_ctx.set(request_id)
        try:
            response = self.get_response(request)
        finally:
            request_id_ctx.reset(token)

        response[self.HEADER_NAME] = request_id
        return response
