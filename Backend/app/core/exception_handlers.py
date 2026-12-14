import logging

from fastapi import Request
from fastapi.responses import JSONResponse
from app.core.exceptions import AppException
from starlette.exceptions import HTTPException as StarletteHTTPException
from fastapi.responses import Response
from fastapi.utils import is_body_allowed_for_status_code
from fastapi.exceptions import RequestValidationError
import time
logger = logging.getLogger(__name__)


async def app_exception_handler(
    request: Request,
    exc: AppException
) -> JSONResponse:

    logger.log(
    logging.ERROR if exc.status_code >= 500 else logging.WARNING,
    "%s | %s | %s",
    request.method,
    request.url.path,
    exc.error_code
)

    return JSONResponse(
        status_code=exc.status_code,
        content={
            "success": False,
            "message": exc.message,
            "error_code": exc.error_code
        }
    )
async def unexpected_exception_handler(
    request: Request,
    exc: Exception
) -> JSONResponse:

    request_id = get_request_id(request)

    headers = {
        "X-Request-ID": request_id
    }

    start_time = getattr(request.state, "start_time", None)

    if start_time is not None:
        process_time = (time.perf_counter() - start_time) * 1000

        headers["X-Process-Time-MS"] = f"{process_time:.2f}"

    logger.exception(
    "Unexpected error | %s | %s",
    request.method,
    request.url.path,
    extra={"request_id": get_request_id(request)}
)

    return JSONResponse(
        status_code=500,
        headers=headers,
        content={
            "success": False,
            "message": "An unexpected error occurred",
            "error_code": "INTERNAL_SERVER_ERROR"
        }
    )

async def http_exception_handler(
    request: Request,
    exc: StarletteHTTPException
) -> Response:

    logger.log(
    logging.ERROR if exc.status_code >= 500 else logging.WARNING,
    "HTTP Error | %s | %s | %s",
    request.method,
    request.url.path,
    exc.status_code
)

    if not is_body_allowed_for_status_code(exc.status_code):
        return Response(
            status_code=exc.status_code,
            headers=exc.headers
        )

    return JSONResponse(
        status_code=exc.status_code,
        headers=exc.headers,
        content={
            "success": False,
            "message": (
                exc.detail if exc.status_code < 500
                else "Internal server error"
            ),
            "error_code": f"HTTP_{exc.status_code}"
        }
    )

async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError
) -> JSONResponse:

    errors = [
        {
            "field": ".".join(str(item) for item in error["loc"]),
            "message": error["msg"],
            "type": error["type"]
        }
        for error in exc.errors()
    ]

    logger.warning(
    "Validation error | %s | %s",
    request.method,
    request.url.path
)

    return JSONResponse(
        status_code=422,
        content={
            "success": False,
            "message": "Request validation failed",
            "error_code": "VALIDATION_ERROR",
            "errors": errors
        }
    )

def get_request_id(request: Request) -> str:
    return getattr(
        request.state,
        "request_id",
        "unknown"
    )