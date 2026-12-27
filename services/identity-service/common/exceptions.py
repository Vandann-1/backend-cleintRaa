import logging

from django.core.exceptions import PermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger(__name__)


def custom_exception_handler(exc, context):
    """Return consistent JSON error envelopes without leaking internal traces."""
    if isinstance(exc, DjangoValidationError):
        exc = APIException(detail=exc.messages if hasattr(exc, "messages") else str(exc))
        exc.status_code = status.HTTP_400_BAD_REQUEST
    elif isinstance(exc, Http404):
        return Response(
            {
                "success": False,
                "error": {"code": "not_found", "message": "Resource not found.", "details": None},
            },
            status=status.HTTP_404_NOT_FOUND,
        )
    elif isinstance(exc, PermissionDenied):
        return Response(
            {
                "success": False,
                "error": {
                    "code": "permission_denied",
                    "message": "You do not have permission to perform this action.",
                    "details": None,
                },
            },
            status=status.HTTP_403_FORBIDDEN,
        )

    response = exception_handler(exc, context)
    if response is None:
        logger.exception("Unhandled exception in API view", exc_info=exc)
        return Response(
            {
                "success": False,
                "error": {
                    "code": "internal_server_error",
                    "message": "An unexpected internal error occurred.",
                    "details": None,
                },
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    code = getattr(exc, "default_code", "error")
    if isinstance(response.data, dict) and "detail" in response.data:
        detail = response.data["detail"]
        message = str(detail)
        code = getattr(detail, "code", code)
        details = None
    elif isinstance(response.data, list):
        message = str(response.data[0]) if response.data else "Request failed."
        details = response.data
    else:
        message = "Validation failed." if response.status_code == 400 else "Request failed."
        details = response.data

    response.data = {
        "success": False,
        "error": {"code": str(code), "message": message, "details": details},
    }
    return response
