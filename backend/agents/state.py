"""LangGraph state definition for the DevPilot autonomous workflow."""

from typing import Any, TypedDict


class AgentState(TypedDict, total=False):
    """Shared state passed across LangGraph agent nodes."""

    task_id: str
    repository_url: str
    default_branch: str
    issue_number: int
    issue_title: str
    issue_description: str
    access_token: str | None
    demo_mode: bool

    workspace_path: str
    analysis_context: dict[str, Any]
    plan: dict[str, Any]
    code_summary: str
    code_changes: list[dict[str, str]]
    diff_patch: str

    test_result: dict[str, Any]
    repair_attempts: int
    max_repair_attempts: int

    review_result: dict[str, Any]
    pull_request: dict[str, Any]

    current_node: str
    status: str
    error_message: str | None
    token_usage: dict[str, int]
