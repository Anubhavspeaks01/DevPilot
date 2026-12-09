"""Tests for SQLAlchemy models, encryption, URL validation, and secret redaction."""

import pytest
from app.core.exceptions import ValidationError
from app.core.logging import redact_secrets_processor
from app.core.security import TokenEncryptor, validate_github_repo_url
from app.models.domain import (
    AgentRun,
    AgentRunStatus,
    ChangeType,
    CodeChange,
    PullRequest,
    PullRequestStatus,
    Repository,
    Task,
    TaskStatus,
    TestResult,
    User,
)
from sqlalchemy.orm import Session


def test_full_domain_model_relationships(db_session: Session) -> None:
    user = User(github_id=999, github_login="devpilot-user", email="dev@example.com")
    db_session.add(user)
    db_session.flush()

    repo = Repository(
        user_id=user.id,
        github_repo_id=555,
        name="web-app",
        full_name="devpilot-user/web-app",
        repository_url="https://github.com/devpilot-user/web-app",
    )
    db_session.add(repo)
    db_session.flush()

    task = Task(
        repository_id=repo.id,
        issue_number=42,
        issue_title="Fix login email validation",
        issue_description="Return 400 on missing email",
        status=TaskStatus.COMPLETED,
    )
    db_session.add(task)
    db_session.flush()

    run = AgentRun(
        task_id=task.id,
        node_name="planner",
        status=AgentRunStatus.COMPLETED,
        input_summary="Issue #42",
        output_summary="Modify auth/login.py",
    )
    change = CodeChange(
        task_id=task.id,
        file_path="auth/login.py",
        diff="+ if not email: raise HTTPException(400)",
        change_type=ChangeType.MODIFIED,
        summary="Validate email presence",
    )
    test_result = TestResult(
        task_id=task.id,
        attempt=1,
        total_tests=12,
        passed=12,
        failed=0,
        execution_logs="12 passed in 0.42s",
    )
    pr = PullRequest(
        task_id=task.id,
        pr_number=7,
        pr_url="https://github.com/devpilot-user/web-app/pull/7",
        branch_name="devpilot/issue-42",
        title="Fix missing email validation in login API",
        status=PullRequestStatus.OPEN,
        review_approved=True,
        review_summary="Clean validation and unit test coverage.",
    )
    db_session.add_all([run, change, test_result, pr])
    db_session.commit()

    db_session.refresh(task)
    assert len(task.agent_runs) == 1
    assert len(task.code_changes) == 1
    assert len(task.test_results) == 1
    assert task.pull_request is not None
    assert task.pull_request.pr_number == 7


def test_token_encryption_roundtrip() -> None:
    encryptor = TokenEncryptor(encryption_key="", fallback_secret="test-secret-key")
    raw = "gho_example_sensitive_oauth_token_12345"
    encrypted = encryptor.encrypt(raw)
    assert encrypted != raw
    assert raw not in encrypted
    assert encryptor.decrypt(encrypted) == raw


def test_validate_github_repo_url() -> None:
    normalized, owner, repo = validate_github_repo_url("https://github.com/octocat/hello-world.git")
    assert normalized == "https://github.com/octocat/hello-world"
    assert owner == "octocat"
    assert repo == "hello-world"

    for bad_url in [
        "http://github.com/octocat/hello-world",
        "ssh://git@github.com/octocat/hello-world.git",
        "file:///etc/passwd",
        "https://evil.com/octocat/hello-world",
        "https://github.com/octocat/hello-world?token=abc",
        "https://github.com/../etc",
    ]:
        with pytest.raises(ValidationError):
            validate_github_repo_url(bad_url)


def test_secret_redaction_in_logs() -> None:
    payload = {
        "event": "oauth_callback",
        "access_token": "super-secret-value",
        "message": "Using ghp_abcdefghijklmnopqrstuvwxyz123456 for request",
    }
    redacted = redact_secrets_processor(None, "info", payload)
    assert redacted["access_token"] == "[REDACTED]"
    assert "ghp_" not in redacted["message"]
    assert "[REDACTED_GITHUB_TOKEN]" in redacted["message"]
