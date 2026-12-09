"""Pydantic schemas for dashboard summary."""

from datetime import datetime

from pydantic import BaseModel


class RecentTaskSummary(BaseModel):
    """Compact representation of a task on the dashboard."""

    id: str
    repository_id: str
    repository_name: str
    issue_number: int
    issue_title: str
    status: str
    created_at: datetime
    updated_at: datetime


class ConnectedRepositorySummary(BaseModel):
    """Compact representation of a connected repository."""

    id: str
    name: str
    full_name: str
    default_branch: str
    repository_url: str


class DashboardSummaryResponse(BaseModel):
    """Aggregated platform metrics derived from database state."""

    total_repositories: int
    total_tasks: int
    completed_tasks: int
    failed_tasks: int
    running_tasks: int
    pending_tasks: int
    repositories: list[ConnectedRepositorySummary]
    recent_tasks: list[RecentTaskSummary]
