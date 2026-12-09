"""Sandbox test framework detection, execution, and structured pytest output parsing."""

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from app.core.config import Settings

from sandbox.docker_manager import ContainerExecutionResult, DockerManager

_PYTEST_COUNT_RE = re.compile(
    r"(?:(\d+)\s+failed)?[,\s]*(?:(\d+)\s+passed)?[,\s]*(?:(\d+)\s+errors?)?",
    re.IGNORECASE,
)
_PYTEST_FAILED_LINE_RE = re.compile(r"^FAILED\s+([^\s]+)(?:\s+-\s+(.*))?$", re.MULTILINE)


@dataclass(slots=True)
class SandboxTestReport:
    """Structured test execution report returned by SandboxExecutor."""

    framework: str
    command: list[str]
    exit_code: int
    total_tests: int
    passed: int
    failed: int
    failing_tests: list[str] = field(default_factory=list)
    execution_logs: str = ""
    timed_out: bool = False
    container_name: str = ""

    @property
    def success(self) -> bool:
        return self.exit_code == 0 and self.failed == 0 and not self.timed_out

    def to_dict(self) -> dict:
        return {
            "framework": self.framework,
            "command": self.command,
            "exit_code": self.exit_code,
            "total_tests": self.total_tests,
            "passed": self.passed,
            "failed": self.failed,
            "failing_tests": self.failing_tests,
            "execution_logs": self.execution_logs,
            "timed_out": self.timed_out,
            "container_name": self.container_name,
            "success": self.success,
        }


def _has_python_tests(workspace_path: Path) -> bool:
    for path in workspace_path.rglob("*.py"):
        if any(part in {".git", "node_modules", ".venv", "venv"} for part in path.parts):
            continue
        if path.name.startswith("test_") or path.name.endswith("_test.py"):
            return True
    return False


def detect_test_framework(workspace_path: Path) -> tuple[str, list[str]]:
    """Detect the repository's primary test framework and return (name, command)."""
    pyproject = workspace_path / "pyproject.toml"
    pytest_ini = workspace_path / "pytest.ini"
    has_python_tests = _has_python_tests(workspace_path)

    if pyproject.is_file():
        content = pyproject.read_text(encoding="utf-8", errors="ignore").lower()
        if "pytest" in content and (pytest_ini.is_file() or has_python_tests):
            return "pytest", ["python", "-m", "pytest", "-v", "--tb=short"]

    if pytest_ini.is_file() or has_python_tests:
        return "pytest", ["python", "-m", "pytest", "-v", "--tb=short"]

    package_json = workspace_path / "package.json"
    if package_json.is_file():
        try:
            pkg = json.loads(package_json.read_text(encoding="utf-8"))
            scripts = pkg.get("scripts") or {}
            test_script = str(scripts.get("test") or "").strip()
            if "vitest" in test_script:
                return "vitest", ["npm", "test", "--", "--run"]
            if "jest" in test_script:
                return "jest", ["npm", "test", "--", "--watchAll=false"]
            if test_script and "no test specified" not in test_script.lower():
                return "npm", ["npm", "test"]
            return "none", []
        except Exception:
            return "none", []

    return "none", []


def parse_pytest_output(
    stdout: str,
    stderr: str,
    exit_code: int,
) -> tuple[int, int, int, list[str]]:
    """Parse pytest stdout/stderr into (total, passed, failed, failing_tests)."""
    combined = f"{stdout}\n{stderr}"
    failing_tests: list[str] = []
    for match in _PYTEST_FAILED_LINE_RE.finditer(combined):
        test_id = match.group(1)
        reason = (match.group(2) or "").strip()
        failing_tests.append(f"{test_id}: {reason}" if reason else test_id)

    passed = 0
    failed = 0
    errors = 0

    # Pytest summary lines typically look like: "=== 1 failed, 2 passed in 0.12s ==="
    for line in reversed(combined.splitlines()):
        if ("passed" in line or "failed" in line or "error" in line) and " in " in line:
            p_match = re.search(r"(\d+)\s+passed", line)
            f_match = re.search(r"(\d+)\s+failed", line)
            e_match = re.search(r"(\d+)\s+errors?", line)
            if p_match or f_match or e_match:
                passed = int(p_match.group(1)) if p_match else 0
                failed = int(f_match.group(1)) if f_match else 0
                errors = int(e_match.group(1)) if e_match else 0
                break

    total_failed = failed + errors
    if exit_code != 0 and total_failed == 0:
        total_failed = max(1, len(failing_tests))
    total = passed + total_failed
    return total, passed, total_failed, failing_tests


class SandboxExecutor:
    """Runs repository test suites inside an isolated Docker container."""

    def __init__(self, settings: Settings, docker_manager: DockerManager | None = None) -> None:
        self.docker = docker_manager or DockerManager(settings)

    def run_tests(self, workspace_path: str | Path) -> SandboxTestReport:
        """Detect framework, execute tests inside Docker sandbox, and parse results."""
        ws = Path(workspace_path).resolve()
        framework, command = detect_test_framework(ws)
        if framework == "none":
            return SandboxTestReport(
                framework="none",
                command=[],
                exit_code=0,
                total_tests=0,
                passed=0,
                failed=0,
                failing_tests=[],
                execution_logs=(
                    "No automated test suite configured in repository; "
                    "skipping test execution (0 failures)."
                ),
                timed_out=False,
                container_name="",
            )

        raw: ContainerExecutionResult = self.docker.run_in_container(ws, command)

        combined_logs = "\n".join(
            part for part in (raw.stdout.strip(), raw.stderr.strip()) if part
        )
        if len(combined_logs) > 20000:
            combined_logs = combined_logs[-20000:]

        if framework == "pytest":
            total, passed, failed, failing_tests = parse_pytest_output(
                raw.stdout, raw.stderr, raw.exit_code
            )
        else:
            passed = 1 if raw.exit_code == 0 else 0
            failed = 0 if raw.exit_code == 0 else 1
            total = passed + failed
            failing_tests = ["test suite failed"] if failed else []

        return SandboxTestReport(
            framework=framework,
            command=command,
            exit_code=raw.exit_code,
            total_tests=total,
            passed=passed,
            failed=failed,
            failing_tests=failing_tests,
            execution_logs=combined_logs,
            timed_out=raw.timed_out,
            container_name=raw.container_name,
        )
