"""Curated sample GitHub issues dataset for evaluating DevPilot performance."""

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class BenchmarkIssue:
    """Single benchmark issue case."""

    id: str
    repository_url: str
    issue_number: int
    title: str
    description: str
    category: str
    expected_files: list[str] = field(default_factory=list)


BENCHMARK_ISSUES: list[BenchmarkIssue] = [
    BenchmarkIssue(
        id="bench-auth-01",
        repository_url="https://github.com/devpilot-demo/sample-auth-api",
        issue_number=1,
        title="Fix missing email validation in login API",
        description=(
            "The login endpoint currently returns an internal server error when the email field "
            "is missing. Validate the email field, return HTTP 400 for missing/invalid email, "
            "add unit tests, and preserve valid authentication."
        ),
        category="validation",
        expected_files=["app/api/auth.py", "tests/test_auth.py"],
    ),
    BenchmarkIssue(
        id="bench-auth-02",
        repository_url="https://github.com/devpilot-demo/sample-auth-api",
        issue_number=2,
        title="Return HTTP 400 when password field is missing on login",
        description=(
            "Ensure POST /auth/login validates password presence before calling authenticate_user "
            "and returns HTTP 400 with a clear validation error."
        ),
        category="validation",
        expected_files=["app/api/auth.py", "tests/test_auth.py"],
    ),
    BenchmarkIssue(
        id="bench-sec-03",
        repository_url="https://github.com/devpilot-demo/sample-auth-api",
        issue_number=3,
        title="Normalize uppercase email addresses during login lookup",
        description=(
            "User emails should be matched case-insensitively during authentication so "
            "Alice@Example.com authenticates identically to alice@example.com."
        ),
        category="auth",
        expected_files=["app/services/auth_service.py", "tests/test_auth.py"],
    ),
    BenchmarkIssue(
        id="bench-api-04",
        repository_url="https://github.com/devpilot-demo/sample-auth-api",
        issue_number=4,
        title="Add health endpoint returning service status",
        description=(
            "Expose GET /health returning HTTP 200 with JSON {'status': 'ok'} and add an "
            "integration test."
        ),
        category="api",
        expected_files=["app/main.py", "tests/test_auth.py"],
    ),
    BenchmarkIssue(
        id="bench-err-05",
        repository_url="https://github.com/devpilot-demo/sample-auth-api",
        issue_number=5,
        title="Return structured JSON error detail on invalid credentials",
        description=(
            "Standardize 401 unauthorized responses from POST /auth/login to include a machine-"
            "readable error code alongside detail."
        ),
        category="error-handling",
        expected_files=["app/api/auth.py", "tests/test_auth.py"],
    ),
]
