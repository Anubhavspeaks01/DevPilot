"""Task creation, inspection, cancellation, code changes, tests, and PR endpoints."""

import asyncio
import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse
from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.core.exceptions import NotFoundError
from app.core.logging import get_logger
from app.database.session import SessionLocal, get_db
from app.models.domain import Repository, Task, TaskStatus, User
from app.schemas.repository import (
    AgentRunOut,
    CodeChangeOut,
    CreateTaskRequest,
    PullRequestOut,
    TaskDetailOut,
    TaskOut,
    TestResultOut,
)

router = APIRouter(prefix="/tasks", tags=["Tasks"])
logger = get_logger(__name__)

TASK_QUEUE_KEY = "devpilot:tasks:queue"


def _to_task_out(task: Task, repo_full_name: str) -> TaskOut:
    return TaskOut(
        id=task.id,
        repository_id=task.repository_id,
        repository_name=repo_full_name,
        issue_number=task.issue_number,
        issue_title=task.issue_title,
        issue_description=task.issue_description,
        status=task.status.value,
        error_message=task.error_message,
        cancel_requested=task.cancel_requested,
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


def _get_owned_task(task_id: str, current_user: User, db: Session) -> Task:
    task = db.scalar(
        select(Task)
        .join(Repository, Task.repository_id == Repository.id)
        .where(Task.id == task_id, Repository.user_id == current_user.id)
        .options(
            selectinload(Task.repository),
            selectinload(Task.agent_runs),
            selectinload(Task.code_changes),
            selectinload(Task.test_results),
            selectinload(Task.pull_request),
        )
    )
    if task is None:
        raise NotFoundError("Task not found")
    return task


@router.post("", response_model=TaskOut, status_code=status.HTTP_201_CREATED, summary="Create task")
def create_task(
    payload: CreateTaskRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TaskOut:
    """Create a DevPilot task for a connected repository issue and enqueue it for execution."""
    repo = db.scalar(
        select(Repository).where(
            Repository.id == payload.repository_id,
            Repository.user_id == current_user.id,
        )
    )
    if repo is None:
        raise NotFoundError("Repository not found")

    task = Task(
        repository_id=repo.id,
        issue_number=payload.issue_number,
        issue_title=payload.issue_title.strip(),
        issue_description=payload.issue_description,
        status=TaskStatus.PENDING,
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    try:
        client = Redis.from_url(settings.redis_url, socket_connect_timeout=1.0)
        try:
            client.rpush(TASK_QUEUE_KEY, task.id)
        finally:
            client.close()
    except RedisError as exc:
        logger.warning("task_enqueue_redis_skipped", task_id=task.id, error=str(exc))

    logger.info(
        "task_created",
        task_id=task.id,
        repository_id=repo.id,
        issue_number=task.issue_number,
    )
    return _to_task_out(task, repo.full_name)


@router.get("", response_model=list[TaskOut], summary="List tasks")
def list_tasks(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TaskOut]:
    """List tasks belonging to the authenticated user's repositories."""
    tasks = db.scalars(
        select(Task)
        .join(Repository, Task.repository_id == Repository.id)
        .where(Repository.user_id == current_user.id)
        .options(selectinload(Task.repository))
        .order_by(Task.created_at.desc())
    ).all()
    return [
        _to_task_out(t, t.repository.full_name if t.repository else "unknown")
        for t in tasks
    ]


@router.get("/{task_id}", response_model=TaskDetailOut, summary="Get task details")
def get_task(
    task_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TaskDetailOut:
    """Return task metadata and node execution timeline."""
    task = _get_owned_task(task_id, current_user, db)
    repo_name = task.repository.full_name if task.repository else "unknown"
    return TaskDetailOut(
        id=task.id,
        repository_id=task.repository_id,
        repository_name=repo_name,
        issue_number=task.issue_number,
        issue_title=task.issue_title,
        issue_description=task.issue_description,
        status=task.status.value,
        error_message=task.error_message,
        cancel_requested=task.cancel_requested,
        created_at=task.created_at,
        updated_at=task.updated_at,
        agent_runs=[
            AgentRunOut(
                id=run.id,
                node_name=run.node_name,
                status=run.status.value,
                input_summary=run.input_summary,
                output_summary=run.output_summary,
                started_at=run.started_at,
                completed_at=run.completed_at,
            )
            for run in task.agent_runs
        ],
    )


@router.post("/{task_id}/cancel", response_model=TaskOut, summary="Cancel a task")
def cancel_task(
    task_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TaskOut:
    """Request cancellation of a pending or running task."""
    task = _get_owned_task(task_id, current_user, db)
    task.cancel_requested = True
    if task.status == TaskStatus.PENDING:
        task.status = TaskStatus.CANCELLED
        task.error_message = "Task cancelled before execution started"
    db.commit()
    db.refresh(task)
    repo_name = task.repository.full_name if task.repository else "unknown"
    logger.info("task_cancel_requested", task_id=task.id, status=task.status.value)
    return _to_task_out(task, repo_name)


@router.get("/{task_id}/changes", response_model=list[CodeChangeOut], summary="Get code changes")
def get_task_changes(
    task_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CodeChangeOut]:
    """Return modified, added, and deleted files with unified diffs."""
    task = _get_owned_task(task_id, current_user, db)
    return [
        CodeChangeOut(
            id=c.id,
            file_path=c.file_path,
            diff=c.diff,
            change_type=c.change_type.value,
            summary=c.summary,
            created_at=c.created_at,
        )
        for c in task.code_changes
    ]


@router.get("/{task_id}/tests", response_model=list[TestResultOut], summary="Get test results")
def get_task_tests(
    task_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TestResultOut]:
    """Return sandbox test run summaries and execution logs."""
    task = _get_owned_task(task_id, current_user, db)
    return [
        TestResultOut(
            id=tr.id,
            attempt=tr.attempt,
            total_tests=tr.total_tests,
            passed=tr.passed,
            failed=tr.failed,
            execution_logs=tr.execution_logs,
            created_at=tr.created_at,
        )
        for tr in task.test_results
    ]


@router.get(
    "/{task_id}/pull-request",
    response_model=PullRequestOut,
    summary="Get pull request details",
)
def get_task_pull_request(
    task_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PullRequestOut:
    """Return Pull Request metadata and AI review summary (human approval required)."""
    task = _get_owned_task(task_id, current_user, db)
    if task.pull_request is None:
        raise NotFoundError("Pull request has not been created for this task yet")
    pr = task.pull_request
    return PullRequestOut(
        id=pr.id,
        pr_number=pr.pr_number,
        pr_url=pr.pr_url,
        branch_name=pr.branch_name,
        title=pr.title,
        status=pr.status.value,
        review_approved=pr.review_approved,
        review_summary=pr.review_summary,
        human_review_required=True,
        created_at=pr.created_at,
    )


def _format_sse(event_name: str, data: dict) -> str:
    return f"event: {event_name}\ndata: {json.dumps(data)}\n\n"


@router.get("/{task_id}/events", summary="Stream real-time task progress via SSE")
async def stream_task_events(
    task_id: str,
    max_polls: int = Query(default=120, ge=1, le=3600),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> StreamingResponse:
    """Stream real-time task status and node updates via Server-Sent Events."""
    initial_task = _get_owned_task(task_id, current_user, db)
    initial_snapshot = {
        "task_id": initial_task.id,
        "task_status": initial_task.status.value,
        "agent_runs": [
            {"node_name": r.node_name, "status": r.status.value}
            for r in initial_task.agent_runs
        ],
        "timestamp": datetime.now(UTC).isoformat(),
    }

    async def _event_generator() -> AsyncIterator[str]:
        yield _format_sse("snapshot", initial_snapshot)
        terminal = {TaskStatus.COMPLETED.value, TaskStatus.FAILED.value, TaskStatus.CANCELLED.value}
        if initial_snapshot["task_status"] in terminal:
            return

        pubsub = None
        redis_client = None
        try:
            redis_client = Redis.from_url(settings.redis_url, socket_connect_timeout=1.0)
            redis_client.ping()
            pubsub = redis_client.pubsub(ignore_subscribe_messages=True)
            pubsub.subscribe(f"devpilot:tasks:{task_id}:events")
        except RedisError:
            if redis_client is not None:
                redis_client.close()
                redis_client = None
            pubsub = None

        last_status = initial_snapshot["task_status"]
        last_run_count = len(initial_snapshot["agent_runs"])

        try:
            for _ in range(max_polls):
                if pubsub is not None:
                    msg = pubsub.get_message(timeout=0.5)
                    if msg and msg.get("data"):
                        raw = msg["data"]
                        payload_str = raw.decode("utf-8") if isinstance(raw, bytes) else str(raw)
                        payload = json.loads(payload_str)
                        yield _format_sse("task_update", payload)
                        if payload.get("task_status") in terminal:
                            break
                        continue

                await asyncio.sleep(1.0)
                with SessionLocal() as poll_db:
                    current = poll_db.get(Task, task_id)
                    if current is None:
                        break
                    cur_status = current.status.value
                    cur_runs = len(current.agent_runs)
                    if cur_status != last_status or cur_runs != last_run_count:
                        last_status = cur_status
                        last_run_count = cur_runs
                        yield _format_sse(
                            "task_update",
                            {
                                "task_id": task_id,
                                "task_status": cur_status,
                                "timestamp": datetime.now(UTC).isoformat(),
                            },
                        )
                    else:
                        yield ": keepalive\n\n"
                    if cur_status in terminal:
                        break
        finally:
            if pubsub is not None:
                pubsub.close()
            if redis_client is not None:
                redis_client.close()

    return StreamingResponse(
        _event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
