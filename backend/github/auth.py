"""GitHub OAuth client for authorization URL generation, token exchange, and user profile."""

from dataclasses import dataclass
from urllib.parse import urlencode

import httpx
from app.core.exceptions import AppError, AuthorizationError

GITHUB_AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
GITHUB_TOKEN_URL = "https://github.com/login/oauth/access_token"
GITHUB_API_BASE = "https://api.github.com"


@dataclass(slots=True)
class GitHubUserProfile:
    """Normalized GitHub user profile fetched from GitHub REST API."""

    github_id: int
    login: str
    email: str | None
    avatar_url: str | None


class GitHubOAuthClient:
    """Async/sync client wrapping GitHub OAuth endpoints."""

    def __init__(self, client_id: str, client_secret: str, redirect_uri: str) -> None:
        self.client_id = client_id
        self.client_secret = client_secret
        self.redirect_uri = redirect_uri

    def build_authorize_url(self, state: str) -> str:
        """Build the GitHub OAuth authorize URL with repo + user:email scopes."""
        params = urlencode(
            {
                "client_id": self.client_id,
                "redirect_uri": self.redirect_uri,
                "scope": "repo read:user user:email",
                "state": state,
            }
        )
        return f"{GITHUB_AUTHORIZE_URL}?{params}"

    async def exchange_code_for_token(self, code: str) -> str:
        """Exchange an OAuth authorization code for a GitHub access token."""
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(
                GITHUB_TOKEN_URL,
                headers={"Accept": "application/json"},
                data={
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "code": code,
                    "redirect_uri": self.redirect_uri,
                },
            )
        if response.status_code >= 400:
            raise AuthorizationError("Failed to exchange GitHub OAuth code")

        payload = response.json()
        access_token = payload.get("access_token")
        if not access_token:
            error_desc = payload.get("error_description") or "GitHub OAuth code exchange failed"
            raise AuthorizationError(error_desc)
        return str(access_token)

    async def fetch_authenticated_user(self, access_token: str) -> GitHubUserProfile:
        """Fetch authenticated GitHub user metadata and primary verified email."""
        headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {access_token}",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        async with httpx.AsyncClient(timeout=15.0) as client:
            user_resp = await client.get(f"{GITHUB_API_BASE}/user", headers=headers)
            if user_resp.status_code == 401:
                raise AuthorizationError("Invalid or expired GitHub access token")
            if user_resp.status_code >= 400:
                raise AppError("Unable to fetch GitHub user profile", status_code=502)

            user_data = user_resp.json()
            email: str | None = user_data.get("email")

            if not email:
                email_resp = await client.get(f"{GITHUB_API_BASE}/user/emails", headers=headers)
                if email_resp.status_code == 200:
                    emails = email_resp.json()
                    primary = next(
                        (e.get("email") for e in emails if e.get("primary") and e.get("verified")),
                        None,
                    )
                    email = primary or (emails[0].get("email") if emails else None)

        return GitHubUserProfile(
            github_id=int(user_data["id"]),
            login=str(user_data["login"]),
            email=email,
            avatar_url=user_data.get("avatar_url"),
        )
