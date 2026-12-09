"""Structured logging with automatic secret redaction."""

import logging
import re
import sys
from typing import Any

import structlog

_SENSITIVE_KEY_PATTERN = re.compile(
    r"(token|secret|password|api_key|authorization|credential)",
    re.IGNORECASE,
)
_GITHUB_TOKEN_PATTERN = re.compile(r"(gh[pousr]_[A-Za-z0-9_]{10,}|github_pat_[A-Za-z0-9_]{10,})")


def _redact_value(value: Any) -> Any:
    if isinstance(value, str):
        return _GITHUB_TOKEN_PATTERN.sub("[REDACTED_GITHUB_TOKEN]", value)
    if isinstance(value, dict):
        return {
            k: "[REDACTED]" if _SENSITIVE_KEY_PATTERN.search(str(k)) else _redact_value(v)
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [_redact_value(item) for item in value]
    return value


def redact_secrets_processor(
    _logger: Any, _method_name: str, event_dict: dict[str, Any]
) -> dict[str, Any]:
    """Structlog processor that strips secrets and GitHub tokens from log payloads."""
    sanitized: dict[str, Any] = {}
    for key, value in event_dict.items():
        if _SENSITIVE_KEY_PATTERN.search(key):
            sanitized[key] = "[REDACTED]"
        else:
            sanitized[key] = _redact_value(value)
    return sanitized


def configure_logging(log_level: str = "INFO") -> None:
    """Configure structlog and standard library logging."""
    level = getattr(logging, log_level.upper(), logging.INFO)
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=level,
        force=True,
    )

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            redact_secrets_processor,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(level),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    """Return a structured logger bound to a module name."""
    return structlog.get_logger(module=name)
