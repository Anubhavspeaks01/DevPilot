"""Health and readiness endpoints."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Response, status
from redis import Redis
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.database.session import check_db_connection, get_db
from app.schemas.health import DependencyStatus, HealthResponse, ReadinessResponse

router = APIRouter(prefix="/health", tags=["Health"])
logger = get_logger(__name__)


@router.get("", response_model=HealthResponse, summary="Liveness check")
def health_check(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Return service liveness and configuration capability flags."""
    return HealthResponse(
        status="ok",
        service=settings.otel_service_name,
        version=settings.app_version,
        environment=settings.app_env,
        github_configured=settings.is_github_configured,
        llm_configured=settings.is_llm_configured,
        timestamp=datetime.now(UTC),
    )


@router.get("/ready", response_model=ReadinessResponse, summary="Readiness check")
def readiness_check(
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ReadinessResponse:
    """Verify database and Redis connectivity before serving traffic."""
    db_status = DependencyStatus(status="ok")
    try:
        check_db_connection(db)
    except Exception as exc:
        logger.warning("database_readiness_failed", error=str(exc))
        db_status = DependencyStatus(status="unavailable", detail="Database connection failed")

    redis_status = DependencyStatus(status="ok")
    try:
        client = Redis.from_url(settings.redis_url, socket_connect_timeout=1.5)
        try:
            client.ping()
        finally:
            client.close()
    except Exception as exc:
        logger.warning("redis_readiness_failed", error=str(exc))
        redis_status = DependencyStatus(status="unavailable", detail="Redis unreachable")

    overall_ready = db_status.status == "ok"
    if not overall_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return ReadinessResponse(
        status="ready" if overall_ready and redis_status.status == "ok" else "degraded",
        database=db_status,
        redis=redis_status,
        timestamp=datetime.now(UTC),
    )
