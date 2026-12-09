"""Dashboard summary endpoint backed by real database queries."""

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.database.session import get_db
from app.models.domain import Repository, Task, TaskStatus
from app.schemas.dashboard import (
    ConnectedRepositorySummary,
    DashboardSummaryResponse,
    RecentTaskSummary,
)

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])

_RUNNING_STATUSES = (
    TaskStatus.CLONING,
    TaskStatus.ANALYZING,
    TaskStatus.PLANNING,
    TaskStatus.CODING,
    TaskStatus.TESTING,
    TaskStatus.REVIEWING,
    TaskStatus.CREATING_PR,
)


@router.get("/summary", response_model=DashboardSummaryResponse, summary="Dashboard summary")
def get_dashboard_summary(db: Session = Depends(get_db)) -> DashboardSummaryResponse:
    """Return real repository and task counts from PostgreSQL/SQLite."""
    total_repositories = db.scalar(select(func.count(Repository.id))) or 0
    total_tasks = db.scalar(select(func.count(Task.id))) or 0
    completed_tasks = (
        db.scalar(select(func.count(Task.id)).where(Task.status == TaskStatus.COMPLETED)) or 0
    )
    failed_tasks = (
        db.scalar(select(func.count(Task.id)).where(Task.status == TaskStatus.FAILED)) or 0
    )
    running_tasks = (
        db.scalar(select(func.count(Task.id)).where(Task.status.in_(_RUNNING_STATUSES))) or 0
    )
    pending_tasks = (
        db.scalar(select(func.count(Task.id)).where(Task.status == TaskStatus.PENDING)) or 0
    )

    repos = db.scalars(
        select(Repository).order_by(Repository.created_at.desc()).limit(10)
    ).all()

    tasks = db.scalars(
        select(Task)
        .options(selectinload(Task.repository))
        .order_by(Task.created_at.desc())
        .limit(10)
    ).all()

    return DashboardSummaryResponse(
        total_repositories=total_repositories,
        total_tasks=total_tasks,
        completed_tasks=completed_tasks,
        failed_tasks=failed_tasks,
        running_tasks=running_tasks,
        pending_tasks=pending_tasks,
        repositories=[
            ConnectedRepositorySummary(
                id=repo.id,
                name=repo.name,
                full_name=repo.full_name,
                default_branch=repo.default_branch,
                repository_url=repo.repository_url,
            )
            for repo in repos
        ],
        recent_tasks=[
            RecentTaskSummary(
                id=task.id,
                repository_id=task.repository_id,
                repository_name=task.repository.full_name if task.repository else "unknown",
                issue_number=task.issue_number,
                issue_title=task.issue_title,
                status=task.status.value,
                created_at=task.created_at,
                updated_at=task.updated_at,
            )
            for task in tasks
        ],
    )
