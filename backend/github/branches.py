"""Git branch creation, commit, and safe push operations."""

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.core.security import validate_github_repo_url

from github.issues import DEMO_REPO_URL

logger = get_logger(__name__)

_GIT_ENV = {
    "GIT_TERMINAL_PROMPT": "0",
    "GIT_ASKPASS": "echo",
}


@dataclass(slots=True)
class BranchCommitResult:
    """Result of committing and optionally pushing changes to a feature branch."""

    branch_name: str
    commit_sha: str
    pushed: bool


class GitBranchManager:
    """Creates feature branches, commits code changes, and pushes safely to GitHub."""

    def create_branch_commit_and_push(
        self,
        *,
        workspace_path: str | Path,
        repository_url: str,
        task_id: str,
        issue_number: int,
        commit_message: str,
        access_token: str | None = None,
    ) -> BranchCommitResult:
        """Create a feature branch, commit workspace changes, and push if remote."""
        ws = Path(workspace_path).resolve()
        short_id = "".join(ch for ch in task_id if ch.isalnum())[:8] or "task"
        branch_name = f"devpilot/issue-{issue_number}-{short_id}"
        env = {**os.environ, **_GIT_ENV}

        subprocess.run(
            ["git", "checkout", "-b", branch_name],
            cwd=ws,
            check=True,
            capture_output=True,
            text=True,
            env=env,
        )
        subprocess.run(
            ["git", "config", "user.name", "DevPilot Agent"],
            cwd=ws,
            check=True,
            capture_output=True,
            text=True,
            env=env,
        )
        subprocess.run(
            ["git", "config", "user.email", "devpilot-agent@users.noreply.github.com"],
            cwd=ws,
            check=True,
            capture_output=True,
            text=True,
            env=env,
        )
        subprocess.run(
            ["git", "add", "-A"],
            cwd=ws,
            check=True,
            capture_output=True,
            text=True,
            env=env,
        )
        subprocess.run(
            ["git", "commit", "-m", commit_message],
            cwd=ws,
            check=True,
            capture_output=True,
            text=True,
            env=env,
        )
        sha_proc = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=ws,
            check=True,
            capture_output=True,
            text=True,
            env=env,
        )
        commit_sha = sha_proc.stdout.strip()

        normalized_url, owner, repo = validate_github_repo_url(repository_url)
        if normalized_url == DEMO_REPO_URL:
            logger.info(
                "demo_branch_committed_locally",
                branch=branch_name,
                commit_sha=commit_sha,
            )
            return BranchCommitResult(branch_name=branch_name, commit_sha=commit_sha, pushed=False)

        if not access_token:
            raise AppError(
                "GitHub access token is required to push branch to remote repository",
                code="github_token_missing",
                status_code=401,
            )

        parsed = urlparse(normalized_url + ".git")
        auth_remote = f"https://x-access-token:{access_token}@{parsed.netloc}{parsed.path}"
        try:
            subprocess.run(
                ["git", "push", auth_remote, f"{branch_name}:{branch_name}"],
                cwd=ws,
                check=True,
                capture_output=True,
                text=True,
                timeout=60,
                env=env,
            )
        except subprocess.CalledProcessError as exc:
            sanitized = (exc.stderr or "").replace(access_token, "[REDACTED]")
            logger.error(
                "git_push_failed",
                repo=f"{owner}/{repo}",
                branch=branch_name,
                error=sanitized,
            )
            raise AppError(
                f"Failed to push branch {branch_name} to {owner}/{repo}",
                code="git_push_failed",
                status_code=502,
            ) from exc

        logger.info("branch_pushed", repo=f"{owner}/{repo}", branch=branch_name)
        return BranchCommitResult(branch_name=branch_name, commit_sha=commit_sha, pushed=True)
