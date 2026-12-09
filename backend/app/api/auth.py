"""GitHub OAuth and demo session authentication endpoints."""

import secrets

from fastapi import APIRouter, Depends, Query, Response
from github.auth import GitHubOAuthClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import SESSION_COOKIE_NAME, get_current_user
from app.core.config import Settings, get_settings
from app.core.exceptions import AuthorizationError, ValidationError
from app.core.logging import get_logger
from app.core.security import TokenEncryptor, create_signed_token, verify_signed_token
from app.database.session import get_db
from app.models.domain import User
from app.schemas.auth import (
    AuthSessionResponse,
    GitHubAuthInitRequest,
    GitHubAuthInitResponse,
    UserPublic,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])
logger = get_logger(__name__)

DEMO_GITHUB_ID = 0
DEMO_GITHUB_LOGIN = "devpilot-demo"


def _to_user_public(user: User) -> UserPublic:
    mode = "demo" if user.github_id == DEMO_GITHUB_ID else "github"
    return UserPublic(
        id=user.id,
        email=user.email,
        github_id=user.github_id,
        github_login=user.github_login,
        avatar_url=user.avatar_url,
        auth_mode=mode,
        created_at=user.created_at,
    )


def _issue_session_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.app_env == "production",
        max_age=86400,
    )


@router.post("/github", response_model=GitHubAuthInitResponse, summary="Initiate GitHub auth")
def initiate_github_auth(
    response: Response,
    body: GitHubAuthInitRequest | None = None,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> GitHubAuthInitResponse:
    """Start GitHub OAuth flow or issue a clearly labeled local demo session."""
    requested_mode = body.mode if body else "oauth"

    if requested_mode == "oauth" and settings.is_github_configured:
        state = create_signed_token(
            {"nonce": secrets.token_urlsafe(16), "purpose": "github_oauth"},
            settings.secret_key,
            ttl_seconds=600,
        )
        oauth = GitHubOAuthClient(
            settings.github_client_id,
            settings.github_client_secret,
            settings.github_redirect_uri,
        )
        return GitHubAuthInitResponse(
            mode="oauth",
            github_configured=True,
            authorize_url=oauth.build_authorize_url(state),
            state=state,
        )

    if requested_mode == "oauth" and not settings.is_github_configured:
        raise ValidationError(
            "GitHub OAuth credentials are not configured. Set GITHUB_CLIENT_ID and "
            "GITHUB_CLIENT_SECRET, or use local demo mode."
        )

    # Local demo mode: upsert deterministic demo user (no raw GitHub token stored).
    user = db.scalar(select(User).where(User.github_id == DEMO_GITHUB_ID))
    if user is None:
        user = User(
            github_id=DEMO_GITHUB_ID,
            github_login=DEMO_GITHUB_LOGIN,
            email="demo@devpilot.local",
        )
        db.add(user)
        db.commit()
        db.refresh(user)

    session_token = create_signed_token({"sub": user.id, "mode": "demo"}, settings.secret_key)
    _issue_session_cookie(response, session_token, settings)
    logger.info("demo_session_created", user_id=user.id)

    return GitHubAuthInitResponse(
        mode="demo",
        github_configured=settings.is_github_configured,
        access_token=session_token,
        user=_to_user_public(user),
    )


@router.get("/callback", response_model=AuthSessionResponse, summary="GitHub OAuth callback")
async def github_oauth_callback(
    response: Response,
    code: str = Query(..., min_length=1),
    state: str = Query(..., min_length=1),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthSessionResponse:
    """Verify OAuth state, exchange code, encrypt GitHub token at rest, and issue session."""
    if not settings.is_github_configured:
        raise ValidationError("GitHub OAuth is not configured on this server")

    state_payload = verify_signed_token(state, settings.secret_key)
    if state_payload.get("purpose") != "github_oauth":
        raise AuthorizationError("Invalid OAuth state purpose")

    oauth = GitHubOAuthClient(
        settings.github_client_id,
        settings.github_client_secret,
        settings.github_redirect_uri,
    )
    github_access_token = await oauth.exchange_code_for_token(code)
    profile = await oauth.fetch_authenticated_user(github_access_token)

    encryptor = TokenEncryptor(settings.token_encryption_key, settings.secret_key)
    encrypted_token = encryptor.encrypt(github_access_token)

    user = db.scalar(select(User).where(User.github_id == profile.github_id))
    if user is None:
        user = User(
            github_id=profile.github_id,
            github_login=profile.login,
            email=profile.email,
            avatar_url=profile.avatar_url,
            encrypted_access_token=encrypted_token,
        )
        db.add(user)
    else:
        user.github_login = profile.login
        user.email = profile.email or user.email
        user.avatar_url = profile.avatar_url
        user.encrypted_access_token = encrypted_token

    db.commit()
    db.refresh(user)

    session_token = create_signed_token({"sub": user.id, "mode": "github"}, settings.secret_key)
    _issue_session_cookie(response, session_token, settings)
    logger.info("github_user_authenticated", user_id=user.id, github_login=user.github_login)

    return AuthSessionResponse(
        access_token=session_token,
        mode="github",
        user=_to_user_public(user),
    )


@router.get("/me", response_model=UserPublic, summary="Get current authenticated user")
def get_me(current_user: User = Depends(get_current_user)) -> UserPublic:
    """Return the authenticated user's profile without exposing credentials."""
    return _to_user_public(current_user)
