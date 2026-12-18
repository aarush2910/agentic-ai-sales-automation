import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from app.middleware.request_tracking import request_tracking_middleware
from app.database.mongodb import create_mongo_client
from app.core.config import get_settings
from app.core.logging import setup_logging
from app.core.exceptions import AppException
from app.core.exception_handlers import (
    app_exception_handler,
    unexpected_exception_handler
)
from starlette.exceptions import HTTPException as StarletteHTTPException
from app.core.exception_handlers import http_exception_handler
from fastapi.exceptions import RequestValidationError
from app.core.exception_handlers import validation_exception_handler
from app.core.context import get_current_request_id
from fastapi.middleware.cors import CORSMiddleware
from app.api.v1.router import api_router
from app.database.indexes import create_indexes

# Application configuration
settings = get_settings()

setup_logging()

logger = logging.getLogger(__name__)


# Application lifecycle
@asynccontextmanager
async def lifespan(app: FastAPI):
    client = create_mongo_client()

    try:
        await client.admin.command("ping")

        app.state.mongo_client = client
        app.state.database = client[settings.MONGODB_DB_NAME]

        logger.info("MongoDB connected successfully")

        await create_indexes(app.state.database)

        logger.info("MongoDB indexes initialized successfully")

        yield

    finally:
        await client.close()
        logger.info("MongoDB disconnected")


# Application initialization
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    lifespan=lifespan
)

app.middleware("http")(request_tracking_middleware)

# Application initialization
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    lifespan=lifespan
)

# Request Tracking Middleware
app.middleware("http")(request_tracking_middleware)

# CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=[
        "GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"
    ],
    allow_headers=[
        "Authorization", "Content-Type"
    ],
    expose_headers=[
        "X-Request-ID", "X-Process-Time-MS"
    ]
)

# Exception handlers
app.add_exception_handler(
    AppException,
    app_exception_handler
)


# Exception handlers
app.add_exception_handler(
    AppException,
    app_exception_handler
)

app.add_exception_handler(
    Exception,
    unexpected_exception_handler
)
app.add_exception_handler(
    StarletteHTTPException,
    http_exception_handler
)
app.add_exception_handler(
    RequestValidationError,
    validation_exception_handler
)

# API Router Registration
app.include_router(api_router)

# API endpoints
@app.get("/")
async def root():
    return {"message": settings.APP_NAME}



@app.get("/test-context")
async def test_context():
    return {
        "request_id": get_current_request_id()
    }