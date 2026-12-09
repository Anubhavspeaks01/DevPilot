"""Security utilities: token encryption at rest and repository URL validation."""

import base64
import hashlib
import hmac
import json
import re
import time
from typing import Any
from urllib.parse import urlparse

from cryptography.fernet import Fernet, InvalidToken

from app.core.exceptions import AuthorizationError, ValidationError

_GITHUB_PATH_PATTERN = re.compile(r"^/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$")


def _derive_fernet_key(raw_key: str, fallback_secret: str) -> bytes:
    """Return a valid 32-byte URL-safe base64 Fernet key."""
    if raw_key:
        candidate = raw_key.encode("utf-8")
        # Validate directly if already a Fernet key; otherwise derive deterministically.
        try:
            Fernet(candidate)
            return candidate
        except ValueError:
            digest = hashlib.sha256(candidate).digest()
            return base64.urlsafe_b64encode(digest)

    digest = hashlib.sha256(fallback_secret.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest)


class TokenEncryptor:
    """Encrypts and decrypts sensitive tokens using Fernet symmetric encryption."""

    def __init__(self, encryption_key: str, fallback_secret: str) -> None:
        key = _derive_fernet_key(encryption_key, fallback_secret)
        self._fernet = Fernet(key)

    def encrypt(self, plaintext: str) -> str:
        """Encrypt a plaintext token into a URL-safe ciphertext string."""
        if not plaintext:
            raise ValueError("Cannot encrypt empty token")
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")

    def decrypt(self, ciphertext: str) -> str:
        """Decrypt an encrypted token back to plaintext."""
        try:
            return self._fernet.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
        except InvalidToken as exc:
            raise ValidationError("Stored token could not be decrypted") from exc


def validate_github_repo_url(url: str) -> tuple[str, str, str]:
    """Validate that a repository URL is a safe HTTPS GitHub repository URL.

    Returns a normalized tuple: (normalized_url, owner, repo_name).
    """
    if not url or not isinstance(url, str):
        raise ValidationError("Repository URL is required")

    parsed = urlparse(url.strip())
    if parsed.scheme != "https":
        raise ValidationError("Only HTTPS GitHub repository URLs are permitted")
    if parsed.netloc.lower() != "github.com":
        raise ValidationError("Repository host must be github.com")
    if parsed.query or parsed.fragment or parsed.username or parsed.password:
        raise ValidationError("Repository URL must not contain credentials, query, or fragments")

    match = _GITHUB_PATH_PATTERN.match(parsed.path)
    if not match:
        raise ValidationError("Repository URL must match https://github.com/<owner>/<repo>")

    owner, repo = match.group(1), match.group(2)
    if owner in {".", ".."} or repo in {".", ".."}:
        raise ValidationError("Invalid owner or repository name")

    normalized = f"https://github.com/{owner}/{repo}"
    return normalized, owner, repo


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(token: str) -> bytes:
    padding = "=" * (-len(token) % 4)
    return base64.urlsafe_b64decode(token + padding)


def create_signed_token(payload: dict[str, Any], secret: str, ttl_seconds: int = 86400) -> str:
    """Create an HMAC-SHA256 signed token with expiration."""
    body = {**payload, "exp": int(time.time()) + ttl_seconds}
    encoded_body = _b64url_encode(json.dumps(body, separators=(",", ":")).encode("utf-8"))
    signature = hmac.new(
        secret.encode("utf-8"), encoded_body.encode("ascii"), hashlib.sha256
    ).digest()
    return f"{encoded_body}.{_b64url_encode(signature)}"


def verify_signed_token(token: str, secret: str) -> dict[str, Any]:
    """Verify HMAC-SHA256 signature and expiration of a signed token."""
    try:
        encoded_body, encoded_sig = token.split(".", 1)
    except ValueError as exc:
        raise AuthorizationError("Invalid session token format") from exc

    expected_sig = hmac.new(
        secret.encode("utf-8"), encoded_body.encode("ascii"), hashlib.sha256
    ).digest()
    try:
        actual_sig = _b64url_decode(encoded_sig)
    except Exception as exc:
        raise AuthorizationError("Malformed session token signature") from exc

    if not hmac.compare_digest(expected_sig, actual_sig):
        raise AuthorizationError("Invalid session token signature")

    try:
        payload = json.loads(_b64url_decode(encoded_body).decode("utf-8"))
    except Exception as exc:
        raise AuthorizationError("Malformed session token payload") from exc

    if int(payload.get("exp", 0)) < int(time.time()):
        raise AuthorizationError("Session token has expired")

    return payload
