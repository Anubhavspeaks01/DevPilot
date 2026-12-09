"""Pydantic schemas for connected repositories, GitHub issues, and task creation."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ConnectRepositoryRequest(BaseModel):
    """Request payload to connect a GitHub repository or built-in local demo repository."""

    repository_url: str = Field(
        default="",
        description="HTTPS GitHub URL (e.g. https://github.com/owner/repo)",
    )
    use_demo: bool = Field(
        default=False,
        description="Connect the built-in local demo repository without GitHub API access.",
    )


class RepositoryOut(BaseModel):
    """Serialized connected repository."""

    id: str
    github_repo_id: int
    name: str
    full_name: str
    repository_url: str
    default_branch: str
    is_demo: bool
    created_at: datetime


class GitHubIssueOut(BaseModel):
    """Serialized GitHub issue."""

    number: int
    title: str
    body: str
    state: str
    labels: list[str]
    html_url: str
    author_login: str
    created_at: str
    updated_at: str
    is_demo: bool


class RepositoryIssuesResponse(BaseModel):
    """Filtered list of repository issues."""

    repository_id: str
    full_name: str
    source: Literal["github", "demo"]
    total: int
    issues: list[GitHubIssueOut]


class CreateTaskRequest(BaseModel):
    """Request to create a DevPilot task from a repository issue."""

    repository_id: str
    issue_number: int = Field(ge=1)
    issue_title: str = Field(min_length=1, max_length=512)
    issue_description: str = ""


class TaskOut(BaseModel):
    """Serialized DevPilot task."""

    id: str
    repository_id: str
    repository_name: str
    issue_number: int
    issue_title: str
    issue_description: str
    status: str
    error_message: str | None = None
    cancel_requested: bool = False
    created_at: datetime
    updated_at: datetime


class AgentRunOut(BaseModel):
    """Serialized LangGraph node execution record."""

    id: str
    node_name: str
    status: str
    input_summary: str | None = None
    output_summary: str | None = None
    started_at: datetime
    completed_at: datetime | None = None


class TaskDetailOut(TaskOut):
    """Detailed task view including agent execution timeline."""

    agent_runs: list[AgentRunOut] = Field(default_factory=list)


class CodeChangeOut(BaseModel):
    """Serialized file change and unified diff."""

    id: str
    file_path: str
    diff: str
    change_type: str
    summary: str | None = None
    created_at: datetime


class TestResultOut(BaseModel):
    """Serialized sandbox test execution report."""

    id: str
    attempt: int
    total_tests: int
    passed: int
    failed: int
    execution_logs: str
    created_at: datetime


class PullRequestOut(BaseModel):
    """Serialized Pull Request metadata and AI review summary."""

    id: str
    pr_number: int
    pr_url: str
    branch_name: str
    title: str
    status: str
    review_approved: bool
    review_summary: str | None = None
    human_review_required: bool = True
    created_at: datetime
