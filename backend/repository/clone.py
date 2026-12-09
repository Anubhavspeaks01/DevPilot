"""Safe repository cloning with URL validation, workspace isolation, and demo fixture."""

import os
import shutil
import subprocess
from pathlib import Path
from urllib.parse import urlparse

from app.core.exceptions import AppError, ValidationError
from app.core.logging import get_logger
from app.core.security import validate_github_repo_url
from github.issues import DEMO_REPO_URL

logger = get_logger(__name__)

_GIT_ENV_OVERRIDES = {
    "GIT_TERMINAL_PROMPT": "0",
    "GIT_ASKPASS": "echo",
}


def resolve_safe_path(workspace_root: Path, relative_path: str) -> Path:
    """Resolve a path strictly inside workspace_root, blocking traversal and escaping symlinks."""
    root_resolved = workspace_root.resolve()
    candidate = (root_resolved / relative_path).resolve()
    if candidate != root_resolved and root_resolved not in candidate.parents:
        raise ValidationError(f"Path escapes workspace boundary: {relative_path}")
    return candidate


def _create_demo_auth_api_repo(target_dir: Path) -> None:
    """Create a realistic local git repository for devpilot-demo/sample-auth-api."""
    files: dict[str, str] = {
        "README.md": (
            "# Sample Auth API\n\n"
            "Minimal FastAPI authentication service used for DevPilot end-to-end verification.\n"
        ),
        "pyproject.toml": (
            '[project]\nname = "sample-auth-api"\nversion = "0.1.0"\n'
            'dependencies = ["fastapi>=0.115.0", "pydantic>=2.10.0"]\n\n'
            '[project.optional-dependencies]\ndev = ["pytest>=8.0.0"]\n'
        ),
        "app/__init__.py": "",
        "app/main.py": (
            "from fastapi import FastAPI\n"
            "from app.api.auth import router as auth_router\n\n"
            'app = FastAPI(title="Sample Auth API")\n'
            "app.include_router(auth_router)\n"
        ),
        "app/api/__init__.py": "",
        "app/api/auth.py": (
            "from fastapi import APIRouter, HTTPException\n"
            "from app.services.auth_service import authenticate_user\n\n"
            'router = APIRouter(prefix="/auth", tags=["auth"])\n\n'
            '@router.post("/login")\n'
            "def login(payload: dict) -> dict:\n"
            '    email = payload["email"]\n'
            '    password = payload.get("password", "")\n'
            "    user = authenticate_user(email=email, password=password)\n"
            "    if not user:\n"
            '        raise HTTPException(status_code=401, detail="Invalid credentials")\n'
            '    return {"status": "ok", "user": user}\n'
        ),
        "app/services/__init__.py": "",
        "app/services/auth_service.py": (
            "USERS = {\n"
            '    "alice@example.com": {"password": "correct-password", "name": "Alice"},\n'
            "}\n\n"
            "def authenticate_user(email: str, password: str) -> dict | None:\n"
            "    record = USERS.get(email)\n"
            '    if not record or record["password"] != password:\n'
            "        return None\n"
            '    return {"email": email, "name": record["name"]}\n'
        ),
        "tests/__init__.py": "",
        "tests/test_auth.py": (
            "from fastapi.testclient import TestClient\n"
            "from app.main import app\n\n"
            "client = TestClient(app)\n\n"
            "def test_login_success() -> None:\n"
            '    resp = client.post("/auth/login", json={\n'
            '        "email": "alice@example.com",\n'
            '        "password": "correct-password",\n'
            "    })\n"
            "    assert resp.status_code == 200\n"
            '    assert resp.json()["status"] == "ok"\n'
        ),
    }

    for rel_path, content in files.items():
        full_path = resolve_safe_path(target_dir, rel_path)
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_text(content, encoding="utf-8")

    git_env = {**os.environ, **_GIT_ENV_OVERRIDES}
    subprocess.run(["git", "init", "-b", "main"], cwd=target_dir, check=True, env=git_env)
    subprocess.run(
        ["git", "config", "user.name", "DevPilot Demo"],
        cwd=target_dir,
        check=True,
        env=git_env,
    )
    subprocess.run(
        ["git", "config", "user.email", "demo@devpilot.local"],
        cwd=target_dir,
        check=True,
        env=git_env,
    )
    subprocess.run(["git", "add", "."], cwd=target_dir, check=True, env=git_env)
    subprocess.run(
        ["git", "commit", "-m", "Initial sample-auth-api commit"],
        cwd=target_dir,
        check=True,
        env=git_env,
    )


class RepositoryCloner:
    """Safely clones GitHub repositories into isolated task workspaces."""

    def __init__(self, workspace_root: str | Path) -> None:
        self.workspace_root = Path(workspace_root).resolve()
        self.workspace_root.mkdir(parents=True, exist_ok=True)

    def clone(
        self,
        repository_url: str,
        task_id: str,
        *,
        branch: str | None = None,
        access_token: str | None = None,
        depth: int = 1,
    ) -> Path:
        """Clone a validated GitHub repository (or demo fixture) into a clean task directory."""
        if not task_id or "/" in task_id or "\\" in task_id or ".." in task_id:
            raise ValidationError("Invalid task_id for workspace directory")

        normalized_url, owner, repo = validate_github_repo_url(repository_url)
        target_dir = resolve_safe_path(self.workspace_root, f"{task_id}/{repo}")
        if target_dir.exists():
            shutil.rmtree(target_dir)
        target_dir.parent.mkdir(parents=True, exist_ok=True)

        if normalized_url == DEMO_REPO_URL:
            _create_demo_auth_api_repo(target_dir)
            logger.info("demo_repository_materialized", task_id=task_id, repo=f"{owner}/{repo}")
            return target_dir

        clone_url = normalized_url + ".git"
        if access_token:
            parsed = urlparse(clone_url)
            clone_url = f"https://x-access-token:{access_token}@{parsed.netloc}{parsed.path}"

        cmd = ["git", "clone", "--depth", str(max(1, depth))]
        if branch:
            cmd.extend(["--branch", branch])
        cmd.extend([clone_url, str(target_dir)])

        git_env = {**os.environ, **_GIT_ENV_OVERRIDES}
        try:
            subprocess.run(
                cmd,
                check=True,
                capture_output=True,
                text=True,
                timeout=120,
                env=git_env,
            )
        except subprocess.TimeoutExpired as exc:
            raise AppError(
                "Repository clone timed out",
                code="clone_timeout",
                status_code=504,
            ) from exc
        except subprocess.CalledProcessError as exc:
            # Never log raw stderr if it might echo a token-bearing URL.
            raw_err = exc.stderr or ""
            sanitized_err = raw_err.replace(access_token, "[REDACTED]") if access_token else raw_err
            logger.error(
                "repository_clone_failed",
                task_id=task_id,
                repo=f"{owner}/{repo}",
                error=sanitized_err,
            )
            raise AppError(
                f"Failed to clone repository {owner}/{repo}",
                code="clone_failed",
                status_code=502,
            ) from exc

        logger.info("repository_cloned", task_id=task_id, repo=f"{owner}/{repo}")
        return target_dir
