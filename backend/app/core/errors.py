"""Stable error codes and the single error envelope (docs/architecture/03-api-design.md §4)."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.domain.plans import PlanLimitExceeded


class ErrorCode(StrEnum):
    VALIDATION_ERROR = "VALIDATION_ERROR"
    AUTH_INVALID_CREDENTIALS = "AUTH_INVALID_CREDENTIALS"
    AUTH_ACCOUNT_LOCKED = "AUTH_ACCOUNT_LOCKED"
    AUTH_EMAIL_NOT_VERIFIED = "AUTH_EMAIL_NOT_VERIFIED"
    AUTH_TOKEN_EXPIRED = "AUTH_TOKEN_EXPIRED"  # noqa: S105 error code, not a secret  # nosec B105
    AUTH_REQUIRED = "AUTH_REQUIRED"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    NOT_FOUND = "NOT_FOUND"
    CONFLICT_DUPLICATE_EMAIL = "CONFLICT_DUPLICATE_EMAIL"
    PLAN_LIMIT_ITEMS = "PLAN_LIMIT_ITEMS"
    PLAN_LIMIT_LOCATIONS = "PLAN_LIMIT_LOCATIONS"
    PLAN_LIMIT_USERS = "PLAN_LIMIT_USERS"
    DOCUMENT_TYPE_NOT_ALLOWED = "DOCUMENT_TYPE_NOT_ALLOWED"
    DOCUMENT_TOO_LARGE = "DOCUMENT_TOO_LARGE"
    IMPORT_TOO_MANY_ROWS = "IMPORT_TOO_MANY_ROWS"
    INVITE_EXPIRED = "INVITE_EXPIRED"
    RATE_LIMITED = "RATE_LIMITED"
    INTERNAL_ERROR = "INTERNAL_ERROR"


class AppError(Exception):
    """Raise from services; converted to the JSON envelope by the handler."""

    def __init__(
        self,
        code: ErrorCode,
        message: str,
        *,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code, self.message, self.status_code, self.details = (
            code,
            message,
            status_code,
            details,
        )


class NotFound(AppError):
    def __init__(self, resource: str = "Resource") -> None:
        super().__init__(ErrorCode.NOT_FOUND, f"{resource} not found", status_code=404)


class PermissionDenied(AppError):
    def __init__(self, message: str = "You do not have permission to perform this action") -> None:
        super().__init__(ErrorCode.PERMISSION_DENIED, message, status_code=403)


_PLAN_CODES = {
    "items": ErrorCode.PLAN_LIMIT_ITEMS,
    "locations": ErrorCode.PLAN_LIMIT_LOCATIONS,
    "users": ErrorCode.PLAN_LIMIT_USERS,
}


_MAKE_ROOM = {
    "items": "Archive something or upgrade",
    "users": "Deactivate someone or upgrade",
}


def _envelope(request: Request, code: str, message: str, details: Any = None) -> dict[str, Any]:
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details,
            "request_id": getattr(request.state, "request_id", None),
        }
    }


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            _envelope(request, exc.code, exc.message, exc.details), status_code=exc.status_code
        )

    @app.exception_handler(PlanLimitExceeded)
    async def _plan_limit(request: Request, exc: PlanLimitExceeded) -> JSONResponse:
        code = _PLAN_CODES.get(exc.resource, ErrorCode.PLAN_LIMIT_ITEMS)
        resource = exc.resource.removesuffix("s") if exc.limit == 1 else exc.resource
        make_room = _MAKE_ROOM.get(exc.resource, "Upgrade")
        msg = f"Your plan allows {exc.limit} {resource}. {make_room} your plan to add more."
        return JSONResponse(
            _envelope(request, code, msg, {"limit": exc.limit, "current": exc.current}),
            status_code=status.HTTP_409_CONFLICT,
        )

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            _envelope(
                request,
                ErrorCode.VALIDATION_ERROR,
                "Invalid request",
                jsonable_encoder(exc.errors()),
            ),
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
