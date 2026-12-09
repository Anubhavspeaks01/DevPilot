"""Tests for DockerManager isolation flags, pytest parsing, and bounded self-repair."""

import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from agents.coder import CodingResult
from agents.graph import build_agent_graph
from agents.llm import LLMClient, LLMUsage
from agents.planner import ImplementationPlan
from app.core.config import Settings
from app.core.exceptions import AppError
from github.issues import DEMO_REPO_URL
from sandbox.docker_manager import DockerManager
from sandbox.executor import (
    SandboxExecutor,
    SandboxTestReport,
    detect_test_framework,
    parse_pytest_output,
)


def test_docker_manager_hardened_command_flags(tmp_path: Path) -> None:
    settings = Settings(
        database_url="sqlite://",
        workspace_root=str(tmp_path),
        sandbox_runtime="runsc",
        sandbox_cpu_limit=1.5,
        sandbox_memory_limit="512m",
    )
    manager = DockerManager(settings)
    ws = tmp_path / "repo"
    ws.mkdir()

    cmd = manager.build_run_command(ws, ["python", "-m", "pytest"], container_name="sbx-1")
    joined = " ".join(cmd)

    assert "--rm" in cmd
    assert "--user 10001:10001" in joined
    assert "--network none" in joined
    assert "--cap-drop=ALL" in cmd
    assert "--security-opt=no-new-privileges:true" in cmd
    assert "--read-only" in cmd
    assert "--cpus 1.5" in joined
    assert "--memory 512m" in joined
    assert "--runtime runsc" in joined
    assert "docker.sock" not in joined


def test_docker_manager_refuses_host_fallback_and_cleans_up_timeouts(tmp_path: Path) -> None:
    settings = Settings(database_url="sqlite://", workspace_root=str(tmp_path))
    manager = DockerManager(settings)
    ws = tmp_path / "repo"
    ws.mkdir()

    with patch.object(manager, "is_docker_available", return_value=False):
        with pytest.raises(AppError) as exc_info:
            manager.run_in_container(ws, ["pytest"])
        assert exc_info.value.code == "docker_unavailable"

    with (
        patch.object(manager, "is_docker_available", return_value=True),
        patch.object(manager, "_force_remove_container") as mock_rm,
        patch(
            "sandbox.docker_manager.subprocess.run",
            side_effect=subprocess.TimeoutExpired(cmd=["docker"], timeout=10),
        ),
    ):
        result = manager.run_in_container(ws, ["pytest"], timeout_seconds=10)
        assert result.timed_out is True
        assert result.exit_code == 124
        mock_rm.assert_called_once()


def test_detect_framework_and_parse_pytest_output(tmp_path: Path) -> None:
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_sample.py").write_text("def test_ok(): pass\n", encoding="utf-8")
    framework, cmd = detect_test_framework(tmp_path)
    assert framework == "pytest"
    assert "pytest" in " ".join(cmd)

    sample_fail = (
        "FAILED tests/test_auth.py::test_login_missing_email - AssertionError: assert 500 == 400\n"
        "========================= 1 failed, 2 passed in 0.14s =========================\n"
    )
    total, passed, failed, failing_tests = parse_pytest_output(sample_fail, "", exit_code=1)
    assert total == 3
    assert passed == 2
    assert failed == 1
    assert len(failing_tests) == 1
    assert "test_login_missing_email" in failing_tests[0]


def test_langgraph_self_repair_loop_recovers_after_failure(tmp_path: Path) -> None:
    settings = Settings(
        database_url="sqlite://",
        workspace_root=str(tmp_path),
        sandbox_max_repair_attempts=3,
    )
    mock_llm = MagicMock(spec=LLMClient)
    mock_llm.openai_api_key = "sk-test"
    mock_llm.gemini_api_key = ""

    plan = ImplementationPlan(
        problem_description="Missing email validation",
        root_cause_hypothesis="KeyError on email",
        implementation_steps=["Validate email"],
        files_to_modify=["app/api/auth.py"],
        tests_to_create_or_update=["tests/test_auth.py"],
    )

    mock_executor = MagicMock()
    mock_executor.run_tests.side_effect = [
        SandboxTestReport(
            framework="pytest",
            command=["python", "-m", "pytest"],
            exit_code=1,
            total_tests=3,
            passed=2,
            failed=1,
            failing_tests=["tests/test_auth.py::test_login_missing_email: 500 != 400"],
            execution_logs="FAILED tests/test_auth.py::test_login_missing_email",
        ),
        SandboxTestReport(
            framework="pytest",
            command=["python", "-m", "pytest"],
            exit_code=0,
            total_tests=3,
            passed=3,
            failed=0,
            execution_logs="3 passed in 0.12s",
        ),
    ]

    repair_logs_seen: list[str | None] = []

    with (
        patch("agents.graph.PlannerAgent.plan", return_value=(plan, LLMUsage())),
        patch("agents.graph.CodingAgent.implement") as mock_implement,
    ):
        def _fake_implement(**kwargs):
            repair_logs_seen.append(kwargs.get("test_failure_logs"))
            return CodingResult(summary="Patched", changes=[], diff_patch="diff", usage=LLMUsage())

        mock_implement.side_effect = _fake_implement
        graph = build_agent_graph(
            settings,
            llm_client=mock_llm,
            sandbox_executor=mock_executor,
            enable_testing=True,
            enable_review_and_pr=False,
        )
        final_state = graph.invoke(
            {
                "task_id": "task-repair-pass",
                "repository_url": DEMO_REPO_URL,
                "default_branch": "main",
                "issue_number": 1,
                "issue_title": "Fix missing email validation",
                "issue_description": "Return 400 on missing email",
                "demo_mode": True,
            }
        )

    assert final_state["repair_attempts"] == 1
    assert final_state["test_result"]["success"] is True
    assert repair_logs_seen[0] is None
    assert "FAILED tests/test_auth.py" in (repair_logs_seen[1] or "")


def test_langgraph_self_repair_stops_after_max_three_attempts(tmp_path: Path) -> None:
    settings = Settings(
        database_url="sqlite://",
        workspace_root=str(tmp_path),
        sandbox_max_repair_attempts=3,
    )
    mock_llm = MagicMock(spec=LLMClient)
    mock_llm.openai_api_key = "sk-test"
    mock_llm.gemini_api_key = ""

    plan = ImplementationPlan(
        problem_description="Persistent failure",
        root_cause_hypothesis="Broken check",
        implementation_steps=["Fix"],
        files_to_modify=["app/api/auth.py"],
        tests_to_create_or_update=["tests/test_auth.py"],
    )

    mock_executor = MagicMock()
    mock_executor.run_tests.return_value = SandboxTestReport(
        framework="pytest",
        command=["python", "-m", "pytest"],
        exit_code=1,
        total_tests=2,
        passed=1,
        failed=1,
        failing_tests=["tests/test_auth.py::test_fail"],
        execution_logs="AssertionError: still failing",
    )

    with (
        patch("agents.graph.PlannerAgent.plan", return_value=(plan, LLMUsage())),
        patch(
            "agents.graph.CodingAgent.implement",
            return_value=CodingResult(summary="Attempt", changes=[], diff_patch="diff"),
        ),
    ):
        graph = build_agent_graph(
            settings,
            llm_client=mock_llm,
            sandbox_executor=mock_executor,
            enable_testing=True,
            enable_review_and_pr=False,
        )
        final_state = graph.invoke(
            {
                "task_id": "task-repair-exhaust",
                "repository_url": DEMO_REPO_URL,
                "default_branch": "main",
                "issue_number": 1,
                "issue_title": "Fix bug",
                "issue_description": "Still fails",
                "demo_mode": True,
            }
        )

    # Initial attempt + 3 repair attempts = 4 total test runs.
    assert mock_executor.run_tests.call_count == 4
    assert final_state["repair_attempts"] == 3
    assert final_state["status"] == "failed"
    assert "3 repair attempts" in (final_state.get("error_message") or "")


def test_detect_framework_skips_pytest_for_js_repo_without_test_script(tmp_path: Path) -> None:
    (tmp_path / "package.json").write_text(
        '{"name": "portfolio", "scripts": {"build": "next build", "lint": "eslint ."}}',
        encoding="utf-8",
    )
    framework, cmd = detect_test_framework(tmp_path)
    assert framework == "none"
    assert cmd == []

    executor = SandboxExecutor(Settings(database_url="sqlite://", workspace_root=str(tmp_path)))
    report = executor.run_tests(tmp_path)
    assert report.success is True
    assert report.framework == "none"
    assert report.failed == 0


def test_llm_client_retries_on_http_429() -> None:
    client = LLMClient(
        Settings(database_url="sqlite://", llm_provider="gemini", gemini_api_key="test-key")
    )
    rate_limit_resp = MagicMock(status_code=429, headers={})
    ok_resp = MagicMock(status_code=200, headers={})
    ok_resp.json.return_value = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {
                            "text": (
                                '{"problem_description":"x","root_cause_hypothesis":"y",'
                                '"implementation_steps":[],"files_to_modify":[],'
                                '"tests_to_create_or_update":[],"potential_risks":[]}'
                            )
                        }
                    ]
                }
            }
        ],
        "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 5, "totalTokenCount": 15},
    }

    with (
        patch("agents.llm.time.sleep") as mock_sleep,
        patch("agents.llm.httpx.Client") as mock_http,
    ):
        mock_http.return_value.__enter__.return_value.post.side_effect = [
            rate_limit_resp,
            ok_resp,
        ]
        plan, usage = client.generate_structured(
            system_prompt="sys",
            user_prompt="usr",
            response_model=ImplementationPlan,
        )

    assert plan.problem_description == "x"
    assert usage.total_tokens == 15
    mock_sleep.assert_called_once()
