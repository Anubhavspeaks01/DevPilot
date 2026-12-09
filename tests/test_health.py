"""Tests for health, readiness, and dashboard summary endpoints."""

from app.models.domain import Repository, Task, TaskStatus, User
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


def test_health_endpoint_returns_ok(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["version"] == "0.1.0"
    assert "github_configured" in payload
    assert "llm_configured" in payload
    assert "X-Request-ID" in response.headers


def test_readiness_endpoint_reports_database_ok(client: TestClient) -> None:
    response = client.get("/api/health/ready")
    # Redis may be unavailable in local unit test environments, so status is 200 with DB ok.
    assert response.status_code == 200
    payload = response.json()
    assert payload["database"]["status"] == "ok"
    assert payload["status"] in {"ready", "degraded"}


def test_dashboard_summary_reflects_real_database_state(
    client: TestClient, db_session: Session
) -> None:
    empty_resp = client.get("/api/dashboard/summary")
    assert empty_resp.status_code == 200
    assert empty_resp.json()["total_repositories"] == 0
    assert empty_resp.json()["total_tasks"] == 0

    user = User(github_id=101, github_login="octocat", email="octo@example.com")
    db_session.add(user)
    db_session.flush()

    repo = Repository(
        user_id=user.id,
        github_repo_id=202,
        name="sample-api",
        full_name="octocat/sample-api",
        repository_url="https://github.com/octocat/sample-api",
        default_branch="main",
    )
    db_session.add(repo)
    db_session.flush()

    db_session.add_all(
        [
            Task(
                repository_id=repo.id,
                issue_number=1,
                issue_title="Fix missing email validation",
                issue_description="Return 400 when email is missing",
                status=TaskStatus.COMPLETED,
            ),
            Task(
                repository_id=repo.id,
                issue_number=2,
                issue_title="Add rate limiter",
                issue_description="Protect login endpoint",
                status=TaskStatus.TESTING,
            ),
        ]
    )
    db_session.commit()

    resp = client.get("/api/dashboard/summary")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_repositories"] == 1
    assert data["total_tasks"] == 2
    assert data["completed_tasks"] == 1
    assert data["running_tasks"] == 1
    assert len(data["repositories"]) == 1
    assert data["repositories"][0]["full_name"] == "octocat/sample-api"
    assert len(data["recent_tasks"]) == 2
