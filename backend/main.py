"""FastAPI application entrypoint for DevPilot."""

import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import app.models  # noqa: F401  # Ensure all SQLAlchemy models are registered on Base.metadata
from app.api.router import api_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.core.telemetry import init_telemetry
from app.database.session import Base, engine
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Initialize logging, telemetry, and schema on application startup."""
    settings = get_settings()
    configure_logging(settings.log_level)
    init_telemetry(settings.otel_service_name, settings.otel_exporter_otlp_endpoint)
    logger = get_logger("app.main")

    # Auto-create tables in local SQLite dev mode; production uses Alembic migrations.
    if settings.database_url.startswith("sqlite"):
        Base.metadata.create_all(bind=engine)

    logger.info(
        "devpilot_backend_started",
        environment=settings.app_env,
        version=settings.app_version,
        github_configured=settings.is_github_configured,
        llm_configured=settings.is_llm_configured,
    )
    yield
    logger.info("devpilot_backend_shutdown")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    application = FastAPI(
        title="DevPilot API",
        description="Autonomous AI Software Engineering Agent Platform API",
        version=settings.app_version,
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(application)

    @application.middleware("http")
    async def request_logging_middleware(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        start = time.perf_counter()
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        response.headers["X-Request-ID"] = request_id
        get_logger("app.http").info(
            "http_request",
            request_id=request_id,
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            duration_ms=duration_ms,
        )
        return response

    application.include_router(api_router)
    return application


app = create_app()
