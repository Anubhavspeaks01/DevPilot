"""Tests for WorkspaceTools, LLMClient, PlannerAgent, CodingAgent, and LangGraph."""

import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from agents.coder import CodingAgent
from agents.graph import build_agent_graph
from agents.llm import LLMClient, LLMUsage
from agents.planner import ImplementationPlan
from agents.tools import WorkspaceTools
from app.core.config import Settings
from app.core.exceptions import AppError, ValidationError
from github.issues import DEMO_REPO_URL
from repository.clone import RepositoryCloner


def test_workspace_tools_sandboxing_and_diff(tmp_path: Path) -> None:
    cloner = RepositoryCloner(tmp_path)
    repo_dir = cloner.clone(DEMO_REPO_URL, "task-tools")
    tools = WorkspaceTools(repo_dir)

    assert "app/api/auth.py" in tools.list_files("app/api")
    snippet = tools.read_file("app/api/auth.py", start_line=1, end_line=15)
    assert "1: from fastapi import APIRouter" in snippet

    hits = tools.search_code("authenticate_user")
    assert len(hits) >= 2

    # Security checks: block traversal, absolute paths, and .git access.
    for bad_path in ("../outside.txt", "/etc/passwd", ".git/config"):
        with pytest.raises(ValidationError):
            tools.read_file(bad_path)
        with pytest.raises(ValidationError):
            tools.write_file(bad_path, "evil")

    err_json = json.loads(tools.dispatch("read_file", {"file_path": "../../etc/passwd"}))
    assert "error" in err_json

    tools.edit_file(
        "app/api/auth.py",
        target='    email = payload["email"]',
        replacement='    email = payload.get("email", "")',
    )
    tools.write_file("app/new_helper.py", "def helper() -> int:\n    return 1\n")

    diff = tools.inspect_diff()
    assert "app/api/auth.py" in diff
    assert "app/new_helper.py" in diff

    records = tools.collect_change_records()
    by_path = {r.file_path: r for r in records}
    assert by_path["app/api/auth.py"].change_type == "modified"
    assert by_path["app/new_helper.py"].change_type == "added"


def test_llm_client_requires_api_keys_and_supports_openai_and_gemini() -> None:
    unconfigured = LLMClient(Settings(database_url="sqlite://", openai_api_key=""))
    with pytest.raises(AppError) as exc_info:
        unconfigured.generate_structured(
            system_prompt="sys",
            user_prompt="user",
            response_model=ImplementationPlan,
        )
    assert exc_info.value.code == "llm_not_configured"

    plan_json = json.dumps(
        {
            "problem_description": "Missing email validation",
            "root_cause_hypothesis": "Direct dict indexing",
            "implementation_steps": ["Validate email"],
            "files_to_modify": ["app/api/auth.py"],
            "tests_to_create_or_update": ["tests/test_auth.py"],
            "potential_risks": ["None"],
        }
    )

    # OpenAI-compatible mocked response
    openai_resp = MagicMock(status_code=200)
    openai_resp.json.return_value = {
        "choices": [{"message": {"content": plan_json}}],
        "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
    }
    openai_client = LLMClient(
        Settings(
            database_url="sqlite://",
            llm_provider="openai_compatible",
            openai_api_key="sk-test",
            openai_base_url="https://example.invalid/v1",
        )
    )
    with patch("agents.llm.httpx.Client") as mock_http:
        mock_http.return_value.__enter__.return_value.post.return_value = openai_resp
        plan, usage = openai_client.generate_structured(
            system_prompt="plan",
            user_prompt="issue",
            response_model=ImplementationPlan,
        )
    assert plan.files_to_modify == ["app/api/auth.py"]
    assert usage.total_tokens == 150

    # Gemini mocked response
    gemini_resp = MagicMock(status_code=200)
    gemini_resp.json.return_value = {
        "candidates": [{"content": {"parts": [{"text": f"```json\n{plan_json}\n```"}]}}],
        "usageMetadata": {
            "promptTokenCount": 80,
            "candidatesTokenCount": 40,
            "totalTokenCount": 120,
        },
    }
    gemini_client = LLMClient(
        Settings(database_url="sqlite://", llm_provider="gemini", gemini_api_key="gem-test")
    )
    with patch("agents.llm.httpx.Client") as mock_http:
        mock_http.return_value.__enter__.return_value.post.return_value = gemini_resp
        plan2, usage2 = gemini_client.generate_structured(
            system_prompt="plan",
            user_prompt="issue",
            response_model=ImplementationPlan,
        )
    assert plan2.problem_description == "Missing email validation"
    assert usage2.total_tokens == 120


def test_coding_agent_tool_loop_with_mocked_llm(tmp_path: Path) -> None:
    cloner = RepositoryCloner(tmp_path)
    repo_dir = cloner.clone(DEMO_REPO_URL, "task-coder")

    mock_llm = MagicMock(spec=LLMClient)
    mock_llm.openai_api_key = "sk-test"
    mock_llm.gemini_api_key = ""

    def fake_tool_loop(*, tool_executor, **_kwargs):
        tool_executor("read_file", {"file_path": "app/api/auth.py"})
        tool_executor(
            "edit_file",
            {
                "file_path": "app/api/auth.py",
                "target": '    email = payload["email"]',
                "replacement": '    email = payload.get("email") or ""',
            },
        )
        return (
            "Updated auth.py",
            LLMUsage(prompt_tokens=200, completion_tokens=60, total_tokens=260),
        )

    mock_llm.run_tool_loop.side_effect = fake_tool_loop

    coder = CodingAgent(mock_llm)
    plan = ImplementationPlan(
        problem_description="Missing email validation",
        root_cause_hypothesis="KeyError on payload['email']",
        implementation_steps=["Validate email"],
        files_to_modify=["app/api/auth.py"],
        tests_to_create_or_update=["tests/test_auth.py"],
    )
    result = coder.implement(
        workspace_path=repo_dir,
        issue_number=1,
        issue_title="Fix missing email validation",
        issue_description="Return 400 when email is missing",
        plan=plan,
    )
    assert result.usage.total_tokens == 260
    assert any(c.file_path == "app/api/auth.py" for c in result.changes)
    assert "payload.get" in result.diff_patch


def test_langgraph_phase4_workflow_end_to_end_demo(tmp_path: Path) -> None:
    settings = Settings(database_url="sqlite://", workspace_root=str(tmp_path))
    events: list[tuple[str, str]] = []

    graph = build_agent_graph(
        settings,
        on_node_event=lambda node, status, _payload: events.append((node, status)),
        enable_testing=False,
    )
    final_state = graph.invoke(
        {
            "task_id": "task-lg-1",
            "repository_url": DEMO_REPO_URL,
            "default_branch": "main",
            "issue_number": 1,
            "issue_title": "Fix missing email validation in login API",
            "issue_description": "Validate email field, return HTTP 400, add unit tests.",
            "demo_mode": True,
        }
    )

    assert ("repository_analyzer", "completed") in events
    assert ("planner", "completed") in events
    assert ("coder", "completed") in events
    assert "app/api/auth.py" in final_state["plan"]["files_to_modify"]
    changed_paths = {c["file_path"] for c in final_state["code_changes"]}
    assert {"app/api/auth.py", "tests/test_auth.py"} <= changed_paths
    assert "status_code=400" in final_state["diff_patch"]

    # Verify the generated fix and unit tests actually pass with pytest.
    workspace = Path(final_state["workspace_path"])
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q"],
        cwd=workspace,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "3 passed" in proc.stdout
