"""Testing Agent executing repository tests inside the Docker sandbox."""

from pathlib import Path

from app.core.logging import get_logger
from sandbox.executor import SandboxExecutor, SandboxTestReport

logger = get_logger(__name__)


class TestingAgent:
    """Executes tests in an isolated Docker sandbox and returns structured diagnostics."""

    def __init__(self, executor: SandboxExecutor) -> None:
        self.executor = executor

    def run(self, workspace_path: str | Path) -> SandboxTestReport:
        """Execute test suite inside the sandbox and return structured test report."""
        report = self.executor.run_tests(workspace_path)
        logger.info(
            "testing_agent_completed",
            framework=report.framework,
            total_tests=report.total_tests,
            passed=report.passed,
            failed=report.failed,
            timed_out=report.timed_out,
        )
        return report
