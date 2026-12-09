"""Pydantic response schemas for health and readiness checks."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Liveness response schema."""

    status: Literal["ok"]
    service: str
    version: str
    environment: str
    github_configured: bool
    llm_configured: bool
    timestamp: datetime


class DependencyStatus(BaseModel):
    """Individual dependency health status."""

    status: Literal["ok", "unavailable", "not_configured"]
    detail: str | None = None


class ReadinessResponse(BaseModel):
    """Readiness probe response including database and Redis status."""

    status: Literal["ready", "degraded"]
    database: DependencyStatus
    redis: DependencyStatus
    timestamp: datetime
