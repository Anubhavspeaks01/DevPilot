"""Integration tests for GitHub OAuth, demo mode, repositories, issues, and tasks."""

from unittest.mock import AsyncMock, patch

from app.core.config import Settings, get_settings
from app.models.domain import User
from fastapi.testclient import TestClient
from github.auth import GitHubUserProfile
from github.issues import GitHubIssueData, GitHubRepoMetadata
from sqlalchemy import select
from sqlalchemy.orm import Session


def test_auth_me_requires_authentication(client: TestClient) -> None:
    response = client.get("/api/auth/me")
    assert response.status_code == 401


def test_oauth_init_fails_cleanly_when_unconfigured(client: TestClient) -> None:
    response = client.post("/api/auth/github", json={"mode": "oauth"})
    assert response.status_code == 422
    assert "not configured" in response.json()["error"]["message"].lower()


def test_github_oauth_flow_encrypts_token_and_never_exposes_it(
    client: TestClient, db_session: Session
) -> None:
    configured_settings = Settings(
        database_url="sqlite://",
        github_client_id="client-id-123",
        github_client_secret="client-secret-456",
        secret_key="test-signing-secret",
    )
    client.app.dependency_overrides[get_settings] = lambda: configured_settings

    init_resp = client.post("/api/auth/github", json={"mode": "oauth"})
    assert init_resp.status_code == 200
    init_data = init_resp.json()
    assert init_data["mode"] == "oauth"
    assert "github.com/login/oauth/authorize" in init_data["authorize_url"]
    state = init_data["state"]

    raw_github_token = "gho_secret_oauth_token_999"
    with (
        patch(
            "app.api.auth.GitHubOAuthClient.exchange_code_for_token",
            new=AsyncMock(return_value=raw_github_token),
        ),
        patch(
            "app.api.auth.GitHubOAuthClient.fetch_authenticated_user",
            new=AsyncMock(
                return_value=GitHubUserProfile(
                    github_id=777,
                    login="octodev",
                    email="octodev@example.com",
                    avatar_url="https://avatars.githubusercontent.com/u/777",
                )
            ),
        ),
    ):
        cb_resp = client.get(f"/api/auth/callback?code=abc123&state={state}")

    assert cb_resp.status_code == 200
    cb_data = cb_resp.json()
    assert cb_data["mode"] == "github"
    assert cb_data["user"]["github_login"] == "octodev"
    assert "encrypted_access_token" not in cb_data["user"]
    assert raw_github_token not in cb_resp.text

    stored_user = db_session.scalar(select(User).where(User.github_id == 777))
    assert stored_user is not None
    assert stored_user.encrypted_access_token is not None
    assert stored_user.encrypted_access_token != raw_github_token

    me_resp = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {cb_data['access_token']}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["auth_mode"] == "github"


def test_demo_auth_connect_repo_filter_issues_and_create_task(client: TestClient) -> None:
    auth_resp = client.post("/api/auth/github", json={"mode": "demo"})
    assert auth_resp.status_code == 200
    token = auth_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    me_resp = client.get("/api/auth/me", headers=headers)
    assert me_resp.status_code == 200
    assert me_resp.json()["auth_mode"] == "demo"
    assert me_resp.json()["github_login"] == "devpilot-demo"

    connect_resp = client.post(
        "/api/repositories/connect",
        json={"use_demo": True},
        headers=headers,
    )
    assert connect_resp.status_code == 201
    repo_data = connect_resp.json()
    assert repo_data["full_name"] == "devpilot-demo/sample-auth-api"
    assert repo_data["is_demo"] is True

    list_resp = client.get("/api/repositories", headers=headers)
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1

    get_resp = client.get(f"/api/repositories/{repo_data['id']}", headers=headers)
    assert get_resp.status_code == 200
    assert get_resp.json()["name"] == "sample-auth-api"

    issues_resp = client.get(
        f"/api/repositories/{repo_data['id']}/issues?q=email&label=bug",
        headers=headers,
    )
    assert issues_resp.status_code == 200
    issues_data = issues_resp.json()
    assert issues_data["source"] == "demo"
    assert issues_data["total"] == 1
    issue = issues_data["issues"][0]
    assert issue["number"] == 1

    task_resp = client.post(
        "/api/tasks",
        json={
            "repository_id": repo_data["id"],
            "issue_number": issue["number"],
            "issue_title": issue["title"],
            "issue_description": issue["body"],
        },
        headers=headers,
    )
    assert task_resp.status_code == 201
    assert task_resp.json()["status"] == "pending"

    tasks_list = client.get("/api/tasks", headers=headers)
    assert tasks_list.status_code == 200
    assert len(tasks_list.json()) == 1


def test_connect_real_github_repo_and_fetch_issues(client: TestClient) -> None:
    auth_resp = client.post("/api/auth/github", json={"mode": "demo"})
    token = auth_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    bad_resp = client.post(
        "/api/repositories/connect",
        json={"repository_url": "https://evil.com/foo/bar"},
        headers=headers,
    )
    assert bad_resp.status_code == 422

    with (
        patch(
            "app.api.repositories.GitHubRepoClient.fetch_repository",
            new=AsyncMock(
                return_value=GitHubRepoMetadata(
                    github_repo_id=4242,
                    name="fastapi-service",
                    full_name="acme/fastapi-service",
                    repository_url="https://github.com/acme/fastapi-service",
                    default_branch="main",
                )
            ),
        ),
        patch(
            "app.api.repositories.GitHubRepoClient.fetch_open_issues",
            new=AsyncMock(
                return_value=[
                    GitHubIssueData(
                        number=15,
                        title="Handle empty payload gracefully",
                        body="Returns 500 instead of 400",
                        state="open",
                        labels=["bug"],
                        html_url="https://github.com/acme/fastapi-service/issues/15",
                        author_login="alice",
                        created_at="2026-12-01T00:00:00Z",
                        updated_at="2026-12-02T00:00:00Z",
                        is_demo=False,
                    )
                ]
            ),
        ),
    ):
        conn = client.post(
            "/api/repositories/connect",
            json={"repository_url": "https://github.com/acme/fastapi-service.git"},
            headers=headers,
        )
        assert conn.status_code == 201
        repo_id = conn.json()["id"]

        issues = client.get(f"/api/repositories/{repo_id}/issues", headers=headers)
        assert issues.status_code == 200
        assert issues.json()["source"] == "github"
        assert issues.json()["total"] == 1
