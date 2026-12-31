import logging
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

log = logging.getLogger("originx")


class AppError(Exception):
    status, code = 400, "bad_request"

    def __init__(self, message: str, details=None):
        super().__init__(message)
        self.message, self.details = message, details


class NotFound(AppError):
    status, code = 404, "not_found"


class Unauthorized(AppError):
    status, code = 401, "unauthorized"


class Forbidden(AppError):
    status, code = 403, "forbidden"


class Conflict(AppError):
    status, code = 409, "conflict"


class TooLarge(AppError):
    status, code = 413, "file_too_large"


class Unsupported(AppError):
    status, code = 415, "unsupported_media"


class Unavailable(AppError):
    status, code = 503, "service_unavailable"


class InvalidPolicy(AppError):
    """Raised when a policy references unknown or ineligible modules or capabilities. Details list each error."""
    status, code = 422, "invalid_policy"


def error_response(request: Request, status: int, code: str, message: str, details=None) -> JSONResponse:
    return JSONResponse(status_code=status, content={"success": False, "error": {
        "code": code, "message": message, "details": details,
        "request_id": getattr(request.state, "request_id", None)}})


def install_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def app_error(request: Request, exc: AppError):
        return error_response(request, exc.status, exc.code, exc.message, exc.details)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError):
        details = [{"field": ".".join(map(str, e["loc"])), "message": e["msg"]} for e in exc.errors()]
        return error_response(request, 422, "validation_error", "Request validation failed", details)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        return error_response(request, exc.status_code, "http_error", str(exc.detail))

    @app.exception_handler(Exception)
    async def unexpected(request: Request, exc: Exception):
        log.exception("Unhandled error")
        return error_response(request, 500, "internal_error", "An unexpected error occurred")
