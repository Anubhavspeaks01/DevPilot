"""GitHub REST API client for repository metadata and issue retrieval."""

from dataclasses import dataclass

import httpx
from app.core.exceptions import AppError, NotFoundError

GITHUB_API_BASE = "https://api.github.com"

DEMO_REPO_FULL_NAME = "devpilot-demo/sample-auth-api"
DEMO_REPO_URL = "https://github.com/devpilot-demo/sample-auth-api"


@dataclass(slots=True)
class GitHubRepoMetadata:
    """Normalized repository metadata returned from GitHub."""

    github_repo_id: int
    name: str
    full_name: str
    repository_url: str
    default_branch: str
    description: str | None = None
    open_issues_count: int = 0
    is_demo: bool = False


@dataclass(slots=True)
class GitHubIssueData:
    """Normalized GitHub issue payload."""

    number: int
    title: str
    body: str
    state: str
    labels: list[str]
    html_url: str
    author_login: str
    created_at: str
    updated_at: str
    is_demo: bool = False


def get_demo_repository_metadata() -> GitHubRepoMetadata:
    """Return built-in sample repository metadata for local demo mode."""
    return GitHubRepoMetadata(
        github_repo_id=900001,
        name="sample-auth-api",
        full_name=DEMO_REPO_FULL_NAME,
        repository_url=DEMO_REPO_URL,
        default_branch="main",
        description="Local demo FastAPI authentication service for testing DevPilot workflows.",
        open_issues_count=3,
        is_demo=True,
    )


def get_demo_issues() -> list[GitHubIssueData]:
    """Return clearly labeled sample issues for local demo mode."""
    return [
        GitHubIssueData(
            number=1,
            title="Fix missing email validation in login API",
            body=(
                "The login endpoint currently returns an internal server error when the email "
                "field is missing.\n\nExpected behavior:\n"
                "1. Validate the email field.\n"
                "2. Return HTTP 400 for missing email.\n"
                "3. Add appropriate unit tests.\n"
                "4. Ensure existing authentication functionality is not broken."
            ),
            state="open",
            labels=["bug", "auth", "high-priority"],
            html_url=f"{DEMO_REPO_URL}/issues/1",
            author_login="devpilot-demo",
            created_at="2026-12-01T10:00:00Z",
            updated_at="2026-12-08T14:30:00Z",
            is_demo=True,
        ),
        GitHubIssueData(
            number=2,
            title="Add rate limiting middleware to /auth/token endpoint",
            body=(
                "Protect token issuance against brute-force attempts using a configurable "
                "sliding-window rate limit returning HTTP 429."
            ),
            state="open",
            labels=["security", "enhancement"],
            html_url=f"{DEMO_REPO_URL}/issues/2",
            author_login="devpilot-demo",
            created_at="2026-12-03T09:15:00Z",
            updated_at="2026-12-07T16:45:00Z",
            is_demo=True,
        ),
        GitHubIssueData(
            number=3,
            title="Return structured JSON error on expired refresh token",
            body=(
                "Expired refresh tokens currently raise an unhandled exception instead of "
                "returning a 401 JSON payload with error code token_expired."
            ),
            state="open",
            labels=["bug", "api"],
            html_url=f"{DEMO_REPO_URL}/issues/3",
            author_login="devpilot-demo",
            created_at="2026-12-05T11:20:00Z",
            updated_at="2026-12-08T08:10:00Z",
            is_demo=True,
        ),
    ]


class GitHubRepoClient:
    """Client for fetching live repository metadata and open issues from GitHub REST API."""

    def _headers(self, access_token: str | None) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if access_token:
            headers["Authorization"] = f"Bearer {access_token}"
        return headers

    async def fetch_repository(
        self, owner: str, repo: str, access_token: str | None = None
    ) -> GitHubRepoMetadata:
        """Fetch repository metadata from GitHub."""
        url = f"{GITHUB_API_BASE}/repos/{owner}/{repo}"
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.get(url, headers=self._headers(access_token))
        except httpx.HTTPError as exc:
            raise AppError(
                "Unable to reach GitHub API while connecting repository",
                code="github_unreachable",
                status_code=502,
            ) from exc

        if response.status_code == 404:
            raise NotFoundError(
                f"GitHub repository '{owner}/{repo}' not found or requires authentication"
            )
        if response.status_code == 403:
            raise AppError(
                "GitHub API rate limit exceeded or access forbidden",
                code="github_forbidden",
                status_code=502,
            )
        if response.status_code >= 400:
            raise AppError(
                f"GitHub API returned status {response.status_code}",
                code="github_error",
                status_code=502,
            )

        data = response.json()
        return GitHubRepoMetadata(
            github_repo_id=int(data["id"]),
            name=str(data["name"]),
            full_name=str(data["full_name"]),
            repository_url=str(data["html_url"]),
            default_branch=str(data.get("default_branch") or "main"),
            description=data.get("description"),
            open_issues_count=int(data.get("open_issues_count") or 0),
            is_demo=False,
        )

    async def fetch_open_issues(
        self,
        owner: str,
        repo: str,
        access_token: str | None = None,
        *,
        state: str = "open",
        per_page: int = 50,
    ) -> list[GitHubIssueData]:
        """Fetch issues for a repository, excluding pull requests."""
        url = f"{GITHUB_API_BASE}/repos/{owner}/{repo}/issues"
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.get(
                    url,
                    headers=self._headers(access_token),
                    params={"state": state, "per_page": per_page},
                )
        except httpx.HTTPError as exc:
            raise AppError(
                "Unable to reach GitHub API while fetching issues",
                code="github_unreachable",
                status_code=502,
            ) from exc

        if response.status_code == 404:
            raise NotFoundError(f"GitHub repository '{owner}/{repo}' not found")
        if response.status_code >= 400:
            raise AppError(
                f"GitHub API returned status {response.status_code} when fetching issues",
                code="github_error",
                status_code=502,
            )

        issues: list[GitHubIssueData] = []
        for item in response.json():
            # GitHub's /issues endpoint includes Pull Requests; exclude them.
            if "pull_request" in item:
                continue
            labels = [
                str(lbl.get("name", ""))
                for lbl in item.get("labels", [])
                if isinstance(lbl, dict) and lbl.get("name")
            ]
            user_obj = item.get("user") or {}
            issues.append(
                GitHubIssueData(
                    number=int(item["number"]),
                    title=str(item["title"]),
                    body=str(item.get("body") or ""),
                    state=str(item.get("state") or "open"),
                    labels=labels,
                    html_url=str(item["html_url"]),
                    author_login=str(user_obj.get("login") or "unknown"),
                    created_at=str(item.get("created_at") or ""),
                    updated_at=str(item.get("updated_at") or ""),
                    is_demo=False,
                )
            )
        return issues
