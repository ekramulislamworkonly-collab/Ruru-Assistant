from typing import Any

from pydantic import BaseModel


class ErrorDetail(BaseModel):
    """Structured error body returned by global exception handlers."""

    code: str
    message: str
    request_id: str
    details: Any = None


class ErrorResponse(BaseModel):
    """Top-level error response envelope."""

    error: ErrorDetail


class MessageResponse(BaseModel):
    """Generic status/message response."""

    message: str
