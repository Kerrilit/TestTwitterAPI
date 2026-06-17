from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field


class ErrorResponse(BaseModel):
    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)
    request_id: str | None = None


class AppError(Exception):
    status_code = 500
    code = "internal_error"

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class ProviderError(AppError):
    status_code = 502
    code = "provider_error"


class ProviderAuthError(ProviderError):
    status_code = 502
    code = "provider_auth_error"


class ProviderRateLimitError(ProviderError):
    status_code = 429
    code = "provider_rate_limited"


class ProviderUnavailableError(ProviderError):
    status_code = 503
    code = "provider_unavailable"


class ProviderBadResponseError(ProviderError):
    status_code = 502
    code = "provider_bad_response"


class ProviderNotConfiguredError(AppError):
    status_code = 500
    code = "provider_not_configured"


class UnsupportedProviderError(AppError):
    status_code = 400
    code = "unsupported_provider"


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    request_id = getattr(request.state, "request_id", None)
    payload = ErrorResponse(
        code=exc.code,
        message=exc.message,
        details=exc.details,
        request_id=request_id,
    )
    return JSONResponse(status_code=exc.status_code, content=payload.model_dump())


async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    request_id = getattr(request.state, "request_id", None)
    payload = ErrorResponse(
        code="internal_error",
        message="Unexpected internal error.",
        request_id=request_id,
    )
    return JSONResponse(status_code=500, content=payload.model_dump())
