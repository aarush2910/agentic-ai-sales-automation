import logging
import time
from uuid import uuid4

from fastapi import Request
from app.core.context import request_id_context

logger = logging.getLogger(__name__)


async def request_tracking_middleware(
    request: Request,
    call_next
):
    request_id = str(uuid4())

    request.state.request_id = request_id

    start_time = time.perf_counter()
    request.state.start_time = start_time

    token = request_id_context.set(request_id)

    try:
        response = await call_next(request)

        process_time = (time.perf_counter() - start_time) * 1000

        response.headers["X-Request-ID"] = request_id
        response.headers["X-Process-Time-MS"] = f"{process_time:.2f}"
        logger.info(
            "%s | %s | Status: %s | Time: %.2f ms",
            request.method,
            request.url.path,
            response.status_code,
            process_time
)

        return response

    finally:
        request_id_context.reset(token)
