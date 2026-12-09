"""Repository connection, inspection, and GitHub issue listing endpoints."""

from fastapi import APIRouter, Depends, Query, status
from github.issues import (
    DEMO_REPO_FULL_NAME,
    GitHubRepoClient,
    get_demo_issues,
    get_demo_repository_metadata,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_decrypted_github_token
from app.core.config import Settings, get_settings
from app.core.exceptions import NotFoundError
from app.core.logging import get_logger
from app.core.security import validate_github_repo_url
from app.database.session import get_db
from app.models.domain import Repository, User
from app.schemas.repository import (
    ConnectRepositoryRequest,
    GitHubIssueOut,
    RepositoryIssuesResponse,
    RepositoryOut,
)

router = APIRouter(prefix="/repositories", tags=["Repositories"])
logger = get_logger(__name__)


def _to_repository_out(repo: Repository) -> RepositoryOut:
    return RepositoryOut(
        id=repo.id,
        github_repo_id=repo.github_repo_id,
        name=repo.name,
        full_name=repo.full_name,
        repository_url=repo.repository_url,
        default_branch=repo.default_branch,
        is_demo=(repo.full_name == DEMO_REPO_FULL_NAME),
        created_at=repo.created_at,
    )


@router.get("", response_model=list[RepositoryOut], summary="List connected repositories")
def list_repositories(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RepositoryOut]:
    """List repositories connected by the authenticated user."""
    repos = db.scalars(
        select(Repository)
        .where(Repository.user_id == current_user.id)
        .order_by(Repository.created_at.desc())
    ).all()
    return [_to_repository_out(r) for r in repos]


@router.post(
    "/connect",
    response_model=RepositoryOut,
    status_code=status.HTTP_201_CREATED,
    summary="Connect a GitHub repository",
)
async def connect_repository(
    payload: ConnectRepositoryRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RepositoryOut:
    """Validate and connect a GitHub repository (or the built-in local demo repository)."""
    if payload.use_demo:
        meta = get_demo_repository_metadata()
    else:
        _normalized_url, owner, repo_name = validate_github_repo_url(payload.repository_url)
        github_token = get_decrypted_github_token(current_user, settings)
        client = GitHubRepoClient()
        meta = await client.fetch_repository(owner, repo_name, access_token=github_token)

    existing = db.scalar(
        select(Repository).where(
            Repository.user_id == current_user.id,
            Repository.github_repo_id == meta.github_repo_id,
        )
    )
    if existing is not None:
        existing.name = meta.name
        existing.full_name = meta.full_name
        existing.repository_url = meta.repository_url
        existing.default_branch = meta.default_branch
        db.commit()
        db.refresh(existing)
        return _to_repository_out(existing)

    repo = Repository(
        user_id=current_user.id,
        github_repo_id=meta.github_repo_id,
        name=meta.name,
        full_name=meta.full_name,
        repository_url=meta.repository_url,
        default_branch=meta.default_branch,
    )
    db.add(repo)
    db.commit()
    db.refresh(repo)

    logger.info(
        "repository_connected",
        user_id=current_user.id,
        repository_id=repo.id,
        full_name=repo.full_name,
        is_demo=meta.is_demo,
    )
    return _to_repository_out(repo)


@router.get("/{repo_id}", response_model=RepositoryOut, summary="Get repository details")
def get_repository(
    repo_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RepositoryOut:
    """Return details for a connected repository owned by the user."""
    repo = db.scalar(
        select(Repository).where(
            Repository.id == repo_id,
            Repository.user_id == current_user.id,
        )
    )
    if repo is None:
        raise NotFoundError("Repository not found")
    return _to_repository_out(repo)


@router.get(
    "/{repo_id}/issues",
    response_model=RepositoryIssuesResponse,
    summary="List and filter repository issues",
)
async def list_repository_issues(
    repo_id: str,
    q: str = Query(default="", description="Search query matching issue title, body, or #number"),
    label: str = Query(default="", description="Filter issues by label name"),
    state: str = Query(default="open", pattern="^(open|closed|all)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RepositoryIssuesResponse:
    """Fetch open issues from GitHub (or demo dataset) and apply search/label filters."""
    repo = db.scalar(
        select(Repository).where(
            Repository.id == repo_id,
            Repository.user_id == current_user.id,
        )
    )
    if repo is None:
        raise NotFoundError("Repository not found")

    is_demo = repo.full_name == DEMO_REPO_FULL_NAME
    if is_demo:
        raw_issues = get_demo_issues()
        source = "demo"
    else:
        owner, repo_name = repo.full_name.split("/", 1)
        github_token = get_decrypted_github_token(current_user, settings)
        client = GitHubRepoClient()
        raw_issues = await client.fetch_open_issues(
            owner, repo_name, access_token=github_token, state=state
        )
        source = "github"

    query_norm = q.strip().lower()
    label_norm = label.strip().lower()

    filtered = []
    for issue in raw_issues:
        if state != "all" and issue.state != state:
            continue
        if label_norm and not any(lbl.lower() == label_norm for lbl in issue.labels):
            continue
        if query_norm:
            haystack = f"#{issue.number} {issue.title} {issue.body}".lower()
            if query_norm not in haystack:
                continue
        filtered.append(
            GitHubIssueOut(
                number=issue.number,
                title=issue.title,
                body=issue.body,
                state=issue.state,
                labels=issue.labels,
                html_url=issue.html_url,
                author_login=issue.author_login,
                created_at=issue.created_at,
                updated_at=issue.updated_at,
                is_demo=issue.is_demo,
            )
        )

    return RepositoryIssuesResponse(
        repository_id=repo.id,
        full_name=repo.full_name,
        source=source,
        total=len(filtered),
        issues=filtered,
    )
