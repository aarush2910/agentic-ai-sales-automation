import logging
from logging.handlers import RotatingFileHandler

from app.core.config import get_settings, BASE_DIR
from app.core.context import get_current_request_id


class RequestIDFilter(logging.Filter):

    def filter(self, record: logging.LogRecord) -> bool:

        if not hasattr(record, "request_id"):
            record.request_id = get_current_request_id()

        return True


def setup_logging() -> None:

    settings = get_settings()

    log_dir = BASE_DIR / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    console_handler = logging.StreamHandler()

    file_handler = RotatingFileHandler(
        filename=log_dir / "app.log",
        maxBytes=5 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8"
    )

    request_filter = RequestIDFilter()

    console_handler.addFilter(request_filter)
    file_handler.addFilter(request_filter)

    logging.basicConfig(
        level=logging.DEBUG if settings.DEBUG else logging.INFO,
        format=(
            "%(asctime)s | %(levelname)s | %(name)s | "
            "Request ID: %(request_id)s | %(message)s"
        ),
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[console_handler, file_handler]
    )

    logging.getLogger("pymongo").setLevel(logging.WARNING)
