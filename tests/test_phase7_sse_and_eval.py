"""Integration tests for SSE task streaming and real-run evaluation metrics."""

import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock

from app.core.config import Settings
from app.models.domain import (
    AgentRun,
    AgentRunStatus,
    Repository,
    Task,
    TaskStatus,
    TestResult,
    User,
)
from app.services.task_runner import execute_task
from fastapi.testclient import TestClient
from github.issues import DEMO_REPO_URL
from sandbox.executor import SandboxTestReport, parse_pytest_output
from sqlalchemy.orm import Session


def test_sse_events_endpoint_streams_snapshot_for_terminal_task(
    client: TestClient, db_session: Session
) -> None:
    auth_resp = client.post("/api/auth/github", json={"mode": "demo"})
    token = auth_resp.json()["access_token"]

    user = db_session.query(User).first()
    assert user is not None
    repo = Repository(
        user_id=user.id,
        github_repo_id=888,
        name="sse-repo",
        full_name="devpilot-demo/sse-repo",
        repository_url=DEMO_REPO_URL,
    )
    db_session.add(repo)
    db_session.flush()
    task = Task(
        repository_id=repo.id,
        issue_number=1,
        issue_title="Completed SSE check",
        issue_description="Check SSE snapshot",
        status=TaskStatus.COMPLETED,
    )
    db_session.add(task)
    db_session.commit()

    with client.stream(
        "GET", f"/api/tasks/{task.id}/events?token={token}"
    ) as stream_resp:
        assert stream_resp.status_code == 200
        assert "text/event-stream" in stream_resp.headers["content-type"]
        body = "".join(stream_resp.iter_text())

    assert "event: snapshot" in body
    assert '"task_status": "completed"' in body


def test_evaluation_dataset_and_real_run_metrics(
    client: TestClient, db_session: Session, tmp_path: Path
) -> None:
    dataset_resp = client.get("/api/eval/dataset")
    assert dataset_resp.status_code == 200
    dataset = dataset_resp.json()
    assert len(dataset) >= 5
    assert dataset[0]["id"] == "bench-auth-01"

    # Before any task runs, metrics must never fabricate numbers.
    empty_metrics = client.get("/api/eval/metrics").json()
    assert empty_metrics["total_runs"] == 0
    assert empty_metrics["issue_resolution_rate"] is None
    assert empty_metrics["total_tokens"] == 0

    auth_resp = client.post("/api/auth/github", json={"mode": "demo"})
    token = auth_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    repo_resp = client.post(
        "/api/repositories/connect", json={"use_demo": True}, headers=headers
    )
    repo_id = repo_resp.json()["id"]

    task_resp = client.post(
        "/api/tasks",
        json={
            "repository_id": repo_id,
            "issue_number": 1,
            "issue_title": dataset[0]["title"],
            "issue_description": dataset[0]["description"],
        },
        headers=headers,
    )
    task_id = task_resp.json()["id"]

    def _run_pytest_in_ws(ws_path: str | Path) -> SandboxTestReport:
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", "-v"],
            cwd=ws_path,
            capture_output=True,
            text=True,
            check=False,
        )
        total, passed, failed, failing = parse_pytest_output(
            proc.stdout, proc.stderr, proc.returncode
        )
        return SandboxTestReport(
            framework="pytest",
            command=["python", "-m", "pytest", "-v"],
            exit_code=proc.returncode,
            total_tests=total,
            passed=passed,
            failed=failed,
            failing_tests=failing,
            execution_logs=proc.stdout,
        )

    mock_executor = MagicMock()
    mock_executor.run_tests.side_effect = _run_pytest_in_ws

    settings = Settings(database_url="sqlite://", workspace_root=str(tmp_path))
    execute_task(task_id, db=db_session, settings=settings, sandbox_executor=mock_executor)

    # Also add a failed task with recorded token usage to verify rate calculations.
    failed_task = Task(
        repository_id=repo_id,
        issue_number=2,
        issue_title="Failing benchmark run",
        issue_description="Simulated failed run",
        status=TaskStatus.FAILED,
    )
    db_session.add(failed_task)
    db_session.flush()
    db_session.add(
        TestResult(
            task_id=failed_task.id,
            attempt=1,
            total_tests=2,
            passed=1,
            failed=1,
            execution_logs="1 failed",
        )
    )
    db_session.add(
        AgentRun(
            task_id=failed_task.id,
            node_name="workflow_summary",
            status=AgentRunStatus.FAILED,
            output_summary=json.dumps(
                {
                    "token_usage": {
                        "prompt_tokens": 1000,
                        "completion_tokens": 500,
                        "total_tokens": 1500,
                    }
                }
            ),
        )
    )
    db_session.commit()

    metrics_resp = client.get("/api/eval/metrics")
    assert metrics_resp.status_code == 200
    m = metrics_resp.json()
    assert m["total_runs"] == 2
    assert m["resolved_tasks"] == 1
    assert m["issue_resolution_rate"] == 50.0
    assert m["total_test_runs"] == 2
    assert m["passing_test_runs"] == 1
    assert m["test_pass_rate"] == 50.0
    assert m["pr_created_count"] == 1
    assert m["pr_creation_success_rate"] == 50.0
    assert m["total_tokens"] == 1500
    assert m["estimated_cost_total_usd"] > 0
