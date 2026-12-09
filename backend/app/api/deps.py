"""Shared FastAPI dependencies for authentication and user context."""

from fastapi import Cookie, Depends, Header
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import AuthorizationError
from app.core.security import TokenEncryptor, verify_signed_token
from app.database.session import get_db
from app.models.domain import User

SESSION_COOKIE_NAME = "devpilot_session"


def _extract_bearer_token(
    authorization: str | None = Header(default=None),
    devpilot_session: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
    token: str | None = None,
) -> str:
    if authorization and authorization.lower().startswith("bearer "):
        bearer = authorization[7:].strip()
        if bearer:
            return bearer
    if devpilot_session:
        return devpilot_session
    if token:
        return token
    raise AuthorizationError("Authentication required")


def get_current_user(
    token: str = Depends(_extract_bearer_token),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    """Resolve the currently authenticated User from the signed session token."""
    payload = verify_signed_token(token, settings.secret_key)
    user_id = payload.get("sub")
    if not user_id:
        raise AuthorizationError("Invalid session subject")

    user = db.get(User, str(user_id))
    if user is None:
        raise AuthorizationError("Authenticated user not found")
    return user


def get_decrypted_github_token(user: User, settings: Settings) -> str | None:
    """Decrypt the stored GitHub OAuth token if available for this user."""
    if not user.encrypted_access_token:
        return None
    encryptor = TokenEncryptor(settings.token_encryption_key, settings.secret_key)
    return encryptor.decrypt(user.encrypted_access_token)
