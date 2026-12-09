"""Tests for CodeReviewAgent, GitHub branch/PR creation, full workflow, and task APIs."""

import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

from agents.llm import LLMClient
from agents.reviewer import CodeReviewAgent, run_deterministic_security_checks
from app.core.config import Settings
from app.models.domain import Repository, Task, TaskStatus, User
from app.services.task_runner import execute_task
from fastapi.testclient import TestClient
from github.issues import DEMO_REPO_URL
from github.pull_requests import GitHubPullRequestClient
from sandbox.executor import SandboxTestReport, parse_pytest_output
from sqlalchemy.orm import Session


def test_deterministic_security_checks_block_unsafe_diffs() -> None:
    unsafe_diff = (
        "--- a/app/api/auth.py\n"
        "+++ b/app/api/auth.py\n"
        '+API_KEY = "ghp_1234567890abcdef123456"\n'
        "+subprocess.run(cmd, shell=True)\n"
    )
    findings = run_deterministic_security_checks(unsafe_diff)
    assert len(findings) == 2

    settings = Settings(database_url="sqlite://")
    reviewer = CodeReviewAgent(LLMClient(settings))
    review, _usage = reviewer.review(
        issue_number=1,
        issue_title="Add helper",
        diff_patch=unsafe_diff,
        test_summary={"passed": 1, "failed": 0},
        demo_mode=True,
    )
    assert review.approved is False
    assert review.severity == "high"


def test_github_pr_client_opens_pr_without_merging() -> None:
    mock_resp = MagicMock(status_code=201)
    mock_resp.json.return_value = {
        "number": 88,
        "html_url": "https://github.com/acme/api/pull/88",
        "title": "fix: Validate login email (#1)",
        "state": "open",
    }
    pr_client = GitHubPullRequestClient()
    with patch("github.pull_requests.httpx.Client") as mock_http:
        mock_http.return_value.__enter__.return_value.post.return_value = mock_resp
        result = pr_client.create_pull_request(
            repository_url="https://github.com/acme/api",
            branch_name="devpilot/issue-1-abcd1234",
            base_branch="main",
            issue_number=1,
            issue_title="Validate login email",
            plan_summary="Add email check in login endpoint.",
            modified_files=["app/api/auth.py"],
            test_result={"framework": "pytest", "total_tests": 3, "passed": 3, "failed": 0},
            review_summary="Clean fix and tests.",
            access_token="gho_test_token",
        )
    assert result.pr_number == 88
    assert result.status == "open"
    assert result.is_demo is False
    assert "Human Review Required" in result.body


def test_full_task_execution_and_task_endpoints(
    client: TestClient, db_session: Session, tmp_path: Path
) -> None:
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
            "issue_title": "Fix missing email validation in login API",
            "issue_description": "Validate email field and return HTTP 400.",
        },
        headers=headers,
    )
    task_id = task_resp.json()["id"]

    # Mock SandboxExecutor so it runs pytest on the isolated temp workspace
    # without needing a Docker daemon in this test environment.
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
    completed_task = execute_task(
        task_id, db=db_session, settings=settings, sandbox_executor=mock_executor
    )
    assert completed_task.status == TaskStatus.COMPLETED

    detail = client.get(f"/api/tasks/{task_id}", headers=headers)
    assert detail.status_code == 200
    detail_json = detail.json()
    assert detail_json["status"] == "completed"
    node_names = {r["node_name"] for r in detail_json["agent_runs"]}
    expected_nodes = {
        "repository_analyzer",
        "planner",
        "coder",
        "tester",
        "reviewer",
        "github_pr",
    }
    assert expected_nodes <= node_names

    changes = client.get(f"/api/tasks/{task_id}/changes", headers=headers)
    assert changes.status_code == 200
    changed_files = {c["file_path"] for c in changes.json()}
    assert {"app/api/auth.py", "tests/test_auth.py"} <= changed_files

    tests = client.get(f"/api/tasks/{task_id}/tests", headers=headers)
    assert tests.status_code == 200
    assert tests.json()[0]["passed"] == 3
    assert tests.json()[0]["failed"] == 0

    pr = client.get(f"/api/tasks/{task_id}/pull-request", headers=headers)
    assert pr.status_code == 200
    pr_json = pr.json()
    assert pr_json["review_approved"] is True
    assert pr_json["human_review_required"] is True
    assert pr_json["branch_name"].startswith("devpilot/issue-1-")


def test_cancel_pending_task(client: TestClient, db_session: Session) -> None:
    auth_resp = client.post("/api/auth/github", json={"mode": "demo"})
    token = auth_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    user = db_session.query(User).first()
    assert user is not None
    repo = Repository(
        user_id=user.id,
        github_repo_id=1234,
        name="demo",
        full_name="devpilot-demo/demo",
        repository_url=DEMO_REPO_URL,
    )
    db_session.add(repo)
    db_session.flush()
    task = Task(
        repository_id=repo.id,
        issue_number=9,
        issue_title="Pending task",
        issue_description="Cancel test",
        status=TaskStatus.PENDING,
    )
    db_session.add(task)
    db_session.commit()

    cancel_resp = client.post(f"/api/tasks/{task.id}/cancel", headers=headers)
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["status"] == "cancelled"
    assert cancel_resp.json()["cancel_requested"] is True
