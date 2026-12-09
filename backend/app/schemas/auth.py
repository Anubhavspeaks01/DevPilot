"""Pydantic schemas for GitHub OAuth and user session responses."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class UserPublic(BaseModel):
    """Sanitized user profile returned to frontend (never includes access tokens)."""

    id: str
    email: str | None = None
    github_id: int
    github_login: str
    avatar_url: str | None = None
    auth_mode: Literal["github", "demo"]
    created_at: datetime


class GitHubAuthInitRequest(BaseModel):
    """Request to initiate GitHub OAuth or enter local demo mode."""

    mode: Literal["oauth", "demo"] = "oauth"


class GitHubAuthInitResponse(BaseModel):
    """Response containing OAuth authorize URL or direct demo session."""

    mode: Literal["oauth", "demo"]
    github_configured: bool
    authorize_url: str | None = None
    state: str | None = None
    access_token: str | None = None
    user: UserPublic | None = None


class AuthSessionResponse(BaseModel):
    """Authenticated DevPilot session response."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    mode: Literal["github", "demo"]
    user: UserPublic
