import logging

from django.core.exceptions import PermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework import status
from rest_framework.exceptions import (
    APIException,
    AuthenticationFailed,
    NotAuthenticated,
    Throttled,
)
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger(__name__)


class ConflictError(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "Resource conflict."
    default_code = "conflict"


class BadRequestError(APIException):
    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "Bad request."
    default_code = "bad_request"


def _normalize_fields(data) -> dict[str, list[str]]:
    """Flatten DRF validation error payloads into {field: [messages]}."""
    if isinstance(data, dict):
        fields: dict[str, list[str]] = {}
        for key, value in data.items():
            if isinstance(value, list):
                fields[str(key)] = [str(item) for item in value]
            elif isinstance(value, dict):
                nested = _normalize_fields(value)
                for nested_key, nested_msgs in nested.items():
                    fields[f"{key}.{nested_key}"] = nested_msgs
            else:
                fields[str(key)] = [str(value)]
        return fields
    if isinstance(data, list):
        return {"non_field_errors": [str(item) for item in data]}
    return {"non_field_errors": [str(data)]}


def custom_exception_handler(exc, context):
    """Return the unified ClientEra JSON error envelope across all endpoints."""
    if isinstance(exc, DjangoValidationError):
        if hasattr(exc, "message_dict"):
            fields = _normalize_fields(exc.message_dict)
        else:
            fields = {"non_field_errors": list(exc.messages)}
        return Response(
            {
                "error": {
                    "code": "validation_error",
                    "message": "Invalid input",
                    "fields": fields,
                }
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    if isinstance(exc, Http404):
        return Response(
            {"error": {"code": "not_found", "message": "Resource not found."}},
            status=status.HTTP_404_NOT_FOUND,
        )

    if isinstance(exc, PermissionDenied):
        return Response(
            {
                "error": {
                    "code": "permission_denied",
                    "message": "You do not have permission to perform this action.",
                }
            },
            status=status.HTTP_403_FORBIDDEN,
        )

    response = exception_handler(exc, context)
    if response is None:
        logger.exception("Unhandled exception in API view", exc_info=exc)
        return Response(
            {
                "error": {
                    "code": "internal_server_error",
                    "message": "An unexpected internal error occurred.",
                }
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    if response.status_code == status.HTTP_400_BAD_REQUEST:
        if (
            isinstance(response.data, dict)
            and "detail" in response.data
            and len(response.data) == 1
        ):
            detail = response.data["detail"]
            code = str(getattr(detail, "code", getattr(exc, "default_code", "bad_request")))
            return Response(
                {"error": {"code": code, "message": str(detail)}},
                status=status.HTTP_400_BAD_REQUEST,
            )
        fields = _normalize_fields(response.data)
        return Response(
            {
                "error": {
                    "code": "validation_error",
                    "message": "Invalid input",
                    "fields": fields,
                }
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    code = str(getattr(exc, "default_code", "error"))
    if isinstance(exc, (NotAuthenticated, AuthenticationFailed)):
        code = str(getattr(exc.detail, "code", "authentication_failed"))
    elif isinstance(exc, Throttled):
        code = "rate_limited"

    if isinstance(response.data, dict) and "detail" in response.data:
        detail = response.data["detail"]
        message = str(detail)
        code = str(getattr(detail, "code", code))
    elif isinstance(response.data, list) and response.data:
        message = str(response.data[0])
    else:
        message = str(getattr(exc, "detail", "Request failed."))

    response.data = {"error": {"code": code, "message": message}}
    return response
