"""统一响应外壳、请求 ID 与异常映射。

契约（docs/03 §1）：所有响应都是 {code, message, requestId, data}，
业务错误一律 HTTP 200，调用方只判 code。
"""

from __future__ import annotations

import logging
import uuid
from contextvars import ContextVar

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("outsea.api")

_request_id: ContextVar[str] = ContextVar("outsea_request_id", default="-")


class APIError(Exception):
    """业务错误：默认 HTTP 200 + 非 0 业务码。"""

    def __init__(self, code: int, message: str, http_status: int = 200):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status


def new_request_id() -> str:
    return uuid.uuid4().hex[:8]


def current_request_id() -> str:
    return _request_id.get()


def envelope(code: int, message: str, data, request_id: str | None = None) -> dict:
    return {
        "code": code,
        "message": message,
        "requestId": request_id or current_request_id(),
        "data": data,
    }


def ok(data, message: str = "ok") -> dict:
    return envelope(0, message, data)


async def _request_id_middleware(request: Request, call_next):
    request_id = new_request_id()
    token = _request_id.set(request_id)
    try:
        response = await call_next(request)
    finally:
        _request_id.reset(token)
    response.headers["X-Request-Id"] = request_id
    return response


async def _api_error_handler(_request: Request, exc: APIError) -> JSONResponse:
    return JSONResponse(
        envelope(exc.code, exc.message, None), status_code=exc.http_status
    )


async def _validation_error_handler(
    _request: Request, exc: RequestValidationError
) -> JSONResponse:
    error = exc.errors()[0] if exc.errors() else {}
    loc = ".".join(str(part) for part in error.get("loc", []) if part != "body")
    detail = error.get("msg", "invalid request")
    message = f"invalid parameters: {loc}: {detail}" if loc else f"invalid parameters: {detail}"
    return JSONResponse(envelope(40001, message, None), status_code=200)


async def _http_error_handler(
    _request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    if exc.status_code == 404:
        code, message = 40401, "not found"
    elif exc.status_code == 405:
        code, message = 40001, "method not allowed"
    else:
        code, message = 50001, str(exc.detail or "internal server error")
    return JSONResponse(envelope(code, message, None), status_code=200)


async def _unhandled_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    logger.exception("unhandled error", exc_info=exc)
    return JSONResponse(envelope(50001, "internal server error", None), status_code=200)


def install(app: FastAPI) -> None:
    app.middleware("http")(_request_id_middleware)
    app.add_exception_handler(APIError, _api_error_handler)
    app.add_exception_handler(RequestValidationError, _validation_error_handler)
    app.add_exception_handler(StarletteHTTPException, _http_error_handler)
    app.add_exception_handler(Exception, _unhandled_error_handler)
