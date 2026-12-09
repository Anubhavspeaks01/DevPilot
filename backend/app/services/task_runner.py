"""Task runner service bridging the LangGraph workflow with SQLAlchemy and Redis events."""

import json
from datetime import UTC, datetime
from typing import Any

from agents.graph import build_agent_graph
from agents.llm import LLMClient
from github.issues import DEMO_REPO_FULL_NAME
from redis import Redis
from redis.exceptions import RedisError
from sandbox.executor import SandboxExecutor
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.logging import get_logger
from app.core.security import TokenEncryptor
from app.models.domain import (
    AgentRun,
    AgentRunStatus,
    ChangeType,
    CodeChange,
    PullRequest,
    PullRequestStatus,
    Task,
    TaskStatus,
    TestResult,
)

logger = get_logger(__name__)

_NODE_TO_TASK_STATUS = {
    "repository_analyzer": TaskStatus.ANALYZING,
    "planner": TaskStatus.PLANNING,
    "coder": TaskStatus.CODING,
    "repair": TaskStatus.CODING,
    "tester": TaskStatus.TESTING,
    "reviewer": TaskStatus.REVIEWING,
    "github_pr": TaskStatus.CREATING_PR,
}


def publish_task_event(redis_url: str, task_id: str, event: dict[str, Any]) -> None:
    """Best-effort publish of a task progress event to Redis Pub/Sub."""
    try:
        client = Redis.from_url(redis_url, socket_connect_timeout=1.0)
        try:
            client.publish(f"devpilot:tasks:{task_id}:events", json.dumps(event))
        finally:
            client.close()
    except RedisError:
        pass


def execute_task(
    task_id: str,
    *,
    db: Session,
    settings: Settings,
    llm_client: LLMClient | None = None,
    sandbox_executor: SandboxExecutor | None = None,
) -> Task:
    """Execute a pending Task through the full LangGraph pipeline and persist all outputs."""
    task = db.get(Task, task_id)
    if task is None:
        raise ValueError(f"Task {task_id} not found")

    if task.cancel_requested:
        task.status = TaskStatus.CANCELLED
        db.commit()
        db.refresh(task)
        return task

    repo = task.repository
    user = repo.user
    access_token: str | None = None
    if user.encrypted_access_token:
        encryptor = TokenEncryptor(settings.token_encryption_key, settings.secret_key)
        access_token = encryptor.decrypt(user.encrypted_access_token)

    is_demo = repo.full_name == DEMO_REPO_FULL_NAME or user.github_id == 0
    active_runs: dict[str, AgentRun] = {}
    test_attempt_counter = 0

    def _on_node_event(node: str, status: str, payload: dict[str, Any]) -> None:
        nonlocal test_attempt_counter
        db.refresh(task)
        if task.cancel_requested:
            raise RuntimeError("Task cancelled by user")

        if status == "running":
            next_status = _NODE_TO_TASK_STATUS.get(node)
            if next_status:
                task.status = next_status
            run = AgentRun(
                task_id=task.id,
                node_name=node,
                status=AgentRunStatus.RUNNING,
                input_summary=json.dumps(payload)[:2000],
            )
            db.add(run)
            db.commit()
            db.refresh(run)
            active_runs[node] = run
        else:
            run = active_runs.pop(node, None)
            if run is not None:
                run.status = (
                    AgentRunStatus.FAILED
                    if status in {"failed", "exhausted"}
                    else AgentRunStatus.COMPLETED
                )
                run.output_summary = json.dumps(payload)[:4000]
                run.completed_at = datetime.now(UTC)

            if node == "tester" and "total_tests" in payload:
                test_attempt_counter += 1
                db.add(
                    TestResult(
                        task_id=task.id,
                        attempt=test_attempt_counter,
                        total_tests=int(payload.get("total_tests", 0)),
                        passed=int(payload.get("passed", 0)),
                        failed=int(payload.get("failed", 0)),
                        execution_logs=str(payload.get("execution_logs", "")),
                    )
                )
            db.commit()

        publish_task_event(
            settings.redis_url,
            task.id,
            {
                "task_id": task.id,
                "node": node,
                "status": status,
                "task_status": task.status.value,
                "timestamp": datetime.now(UTC).isoformat(),
            },
        )

    task.status = TaskStatus.CLONING
    db.commit()

    graph = build_agent_graph(
        settings,
        llm_client=llm_client,
        sandbox_executor=sandbox_executor,
        on_node_event=_on_node_event,
        enable_testing=True,
        enable_review_and_pr=True,
    )

    try:
        final_state = graph.invoke(
            {
                "task_id": task.id,
                "repository_url": repo.repository_url,
                "default_branch": repo.default_branch,
                "issue_number": task.issue_number,
                "issue_title": task.issue_title,
                "issue_description": task.issue_description,
                "access_token": access_token,
                "demo_mode": is_demo,
            }
        )

        # Persist final CodeChange records.
        code_summary = final_state.get("code_summary", "")
        for change in final_state.get("code_changes") or []:
            ctype = change.get("change_type", "modified")
            db.add(
                CodeChange(
                    task_id=task.id,
                    file_path=change["file_path"],
                    diff=change["diff"],
                    change_type=ChangeType(ctype),
                    summary=code_summary,
                )
            )

        pr_info = final_state.get("pull_request")
        review_info = final_state.get("review_result") or {}
        if pr_info:
            pr_status = pr_info.get("status", "open")
            db.add(
                PullRequest(
                    task_id=task.id,
                    pr_number=int(pr_info["pr_number"]),
                    pr_url=str(pr_info["pr_url"]),
                    branch_name=str(pr_info["branch_name"]),
                    title=str(pr_info["title"]),
                    status=PullRequestStatus(pr_status),
                    review_approved=bool(review_info.get("approved", False)),
                    review_summary=str(review_info.get("summary") or pr_info.get("body") or ""),
                )
            )

        if final_state.get("status") == "failed":
            task.status = TaskStatus.FAILED
            task.error_message = final_state.get("error_message") or "Task failed"
        else:
            task.status = TaskStatus.COMPLETED
            task.error_message = None

        db.add(
            AgentRun(
                task_id=task.id,
                node_name="workflow_summary",
                status=(
                    AgentRunStatus.FAILED
                    if task.status == TaskStatus.FAILED
                    else AgentRunStatus.COMPLETED
                ),
                output_summary=json.dumps(
                    {
                        "token_usage": final_state.get("token_usage")
                        or {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
                    }
                ),
                completed_at=datetime.now(UTC),
            )
        )

        db.commit()
    except Exception as exc:
        db.refresh(task)
        if task.cancel_requested:
            task.status = TaskStatus.CANCELLED
            task.error_message = "Task cancelled by user"
        else:
            task.status = TaskStatus.FAILED
            task.error_message = str(exc)
        db.commit()
        logger.error("task_execution_failed", task_id=task.id, error=str(exc))

    publish_task_event(
        settings.redis_url,
        task.id,
        {
            "task_id": task.id,
            "node": "workflow",
            "status": task.status.value,
            "task_status": task.status.value,
            "timestamp": datetime.now(UTC).isoformat(),
        },
    )
    db.refresh(task)
    return task
