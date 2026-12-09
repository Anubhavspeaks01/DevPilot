"""GitHub Pull Request generation (never auto-merges)."""

from dataclasses import dataclass

import httpx
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.core.security import validate_github_repo_url

from github.issues import DEMO_REPO_URL

logger = get_logger(__name__)

GITHUB_API_BASE = "https://api.github.com"


@dataclass(slots=True)
class PullRequestResult:
    """Metadata for a created Pull Request (or local demo draft)."""

    pr_number: int
    pr_url: str
    branch_name: str
    title: str
    body: str
    status: str
    is_demo: bool = False


def build_pr_description(
    *,
    issue_number: int,
    issue_title: str,
    plan_summary: str,
    modified_files: list[str],
    test_result: dict,
    review_summary: str,
) -> str:
    """Render a detailed Pull Request description with test evidence and review notes."""
    files_md = "\n".join(f"- `{path}`" for path in modified_files) or "- No files modified"
    passed = test_result.get("passed", 0)
    failed = test_result.get("failed", 0)
    total = test_result.get("total_tests", 0)
    framework = test_result.get("framework", "pytest")

    return (
        f"## Summary\n"
        f"Resolves #{issue_number}: {issue_title}\n\n"
        f"{plan_summary}\n\n"
        f"## Modified Files\n{files_md}\n\n"
        f"## Sandbox Test Report\n"
        f"- **Framework**: `{framework}`\n"
        f"- **Results**: {passed}/{total} passed, {failed} failed\n\n"
        f"## AI Code Review Summary\n"
        f"{review_summary}\n\n"
        f"> **Human Review Required**: This Pull Request was generated autonomously by DevPilot. "
        f"A human developer must review and approve all changes before merging.\n"
    )


class GitHubPullRequestClient:
    """Creates GitHub Pull Requests via REST API without ever auto-merging."""

    def create_pull_request(
        self,
        *,
        repository_url: str,
        branch_name: str,
        base_branch: str,
        issue_number: int,
        issue_title: str,
        plan_summary: str,
        modified_files: list[str],
        test_result: dict,
        review_summary: str,
        access_token: str | None = None,
    ) -> PullRequestResult:
        """Open a Pull Request on GitHub (or record a local draft for the demo repository)."""
        normalized_url, owner, repo = validate_github_repo_url(repository_url)
        pr_title = f"fix: {issue_title} (#{issue_number})"[:240]
        pr_body = build_pr_description(
            issue_number=issue_number,
            issue_title=issue_title,
            plan_summary=plan_summary,
            modified_files=modified_files,
            test_result=test_result,
            review_summary=review_summary,
        )

        if normalized_url == DEMO_REPO_URL:
            logger.info("demo_pull_request_recorded", branch=branch_name)
            return PullRequestResult(
                pr_number=issue_number,
                pr_url=f"{DEMO_REPO_URL}/pull/{issue_number}",
                branch_name=branch_name,
                title=pr_title,
                body=pr_body,
                status="draft",
                is_demo=True,
            )

        if not access_token:
            raise AppError(
                "GitHub access token is required to create a Pull Request",
                code="github_token_missing",
                status_code=401,
            )

        url = f"{GITHUB_API_BASE}/repos/{owner}/{repo}/pulls"
        headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {access_token}",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        payload = {
            "title": pr_title,
            "body": pr_body,
            "head": branch_name,
            "base": base_branch,
            "draft": False,
        }

        with httpx.Client(timeout=20.0) as client:
            response = client.post(url, headers=headers, json=payload)

        if response.status_code >= 400:
            raise AppError(
                f"GitHub PR creation failed with HTTP {response.status_code}",
                code="github_pr_failed",
                status_code=502,
            )

        data = response.json()
        logger.info("github_pr_created", repo=f"{owner}/{repo}", pr_number=data["number"])
        return PullRequestResult(
            pr_number=int(data["number"]),
            pr_url=str(data["html_url"]),
            branch_name=branch_name,
            title=str(data["title"]),
            body=pr_body,
            status=str(data.get("state") or "open"),
            is_demo=False,
        )
