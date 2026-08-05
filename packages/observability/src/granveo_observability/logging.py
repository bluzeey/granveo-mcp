"""Structured logging with redaction.

Per architecture section 13.3:
- Structured application log: request_id, trace_id, actor pseudonymous ID,
  tenant ID, tool, decision, error class, no raw tokens/prompts.
- Redact PII and secrets from logs; use correlation IDs and sampled debug captures
  instead of raw prompt logging [S14].
"""

from __future__ import annotations

import logging
import re
import sys
from typing import Any

import structlog

# Patterns for sensitive data redaction
SENSITIVE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("api_key", re.compile(r"(?i)(api[_-]?key|apikey)\s*[=:]\s*\S+")),
    ("bearer_token", re.compile(r"(?i)bearer\s+[a-zA-Z0-9\-._~+/]+=*")),
    ("password", re.compile(r"(?i)(password|passwd|pwd)\s*[=:]\s*\S+")),
    ("secret", re.compile(r"(?i)(secret|client[_-]?secret)\s*[=:]\s*\S+")),
    ("authorization", re.compile(r"(?i)authorization\s*:\s*\S+")),
    ("jwt", re.compile(r"eyJ[a-zA-Z0-9_-]+\.eyJ[a-zA-Z0-9_-]+\.[a-zA-Z0-9_-]+")),
    ("private_key", re.compile(r"-----BEGIN[A-Z\s]+PRIVATE KEY-----")),
    ("credit_card", re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}[\s-]?\d{4}\b")),
    ("ssn", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
    ("email", re.compile(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b")),
]

# Keys to redact in structured log data
SENSITIVE_KEYS = {
    "token",
    "access_token",
    "refresh_token",
    "id_token",
    "api_key",
    "apikey",
    "secret",
    "client_secret",
    "password",
    "passwd",
    "pwd",
    "authorization",
    "auth_header",
    "private_key",
    "privatekey",
    "cookie",
    "cookies",
    "raw_prompt",
    "prompt",
}


def redact_value(value: Any) -> Any:
    """Redact sensitive patterns in a string value."""
    if not isinstance(value, str):
        return value
    redacted = value
    for pattern_name, pattern in SENSITIVE_PATTERNS:
        redacted = pattern.sub(f"[REDACTED:{pattern_name}]", redacted)
    return redacted


def redact_dict(data: dict[str, Any]) -> dict[str, Any]:
    """Redact sensitive keys and patterns in a dictionary."""
    result: dict[str, Any] = {}
    for key, value in data.items():
        key_lower = key.lower()
        if key_lower in SENSITIVE_KEYS:
            result[key] = "[REDACTED]"
        elif isinstance(value, dict):
            result[key] = redact_dict(value)
        elif isinstance(value, list):
            result[key] = [
                redact_dict(v)
                if isinstance(v, dict)
                else redact_value(v)
                if isinstance(v, str)
                else v
                for v in value
            ]
        elif isinstance(value, str):
            result[key] = redact_value(value)
        else:
            result[key] = value
    return result


def redact_processor(_logger: Any, _method_name: str, event_dict: dict[str, Any]) -> dict[str, Any]:
    """structlog processor that redacts sensitive data."""
    return redact_dict(event_dict)


def setup_logging(
    service_name: str = "granveo",
    log_level: str = "info",
    json_output: bool = True,
) -> structlog.BoundLogger:
    """Configure structured logging with redaction and correlation IDs.

    Per architecture section 13.3: JSON structured logs with request_id, trace_id,
    actor pseudonymous ID, tenant ID, tool, decision, error class, no raw tokens/prompts.
    """
    log_level_num = getattr(logging, log_level.upper(), logging.INFO)

    timestamper = structlog.processors.TimeStamper(fmt="iso", utc=True)

    shared_processors: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.StackInfoRenderer(),
        timestamper,
        redact_processor,
    ]

    if json_output:
        renderer: Any = structlog.processors.JSONRenderer()
    else:
        renderer = structlog.dev.ConsoleRenderer()

    structlog.configure(
        processors=[
            *shared_processors,
            structlog.stdlib.filter_by_level,
            structlog.stdlib.PositionalArgumentsFormatter(),
            structlog.processors.format_exc_info,
            structlog.processors.UnicodeDecoder(),
            renderer,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(log_level_num),
        logger_factory=structlog.PrintLoggerFactory(file=sys.stderr),
        cache_logger_on_first_use=True,
    )

    logging.basicConfig(level=log_level_num, stream=sys.stderr, format="%(message)s")

    return structlog.get_logger(service_name)


def bind_request_context(
    request_id: str,
    trace_id: str | None = None,
    actor_id: str | None = None,
    tenant_id: str | None = None,
    tool: str | None = None,
    client_id: str | None = None,
) -> None:
    """Bind request-scoped context to structured log output via contextvars."""
    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(request_id=request_id)
    if trace_id:
        structlog.contextvars.bind_contextvars(trace_id=trace_id)
    if actor_id:
        structlog.contextvars.bind_contextvars(actor_id=actor_id)
    if tenant_id:
        structlog.contextvars.bind_contextvars(tenant_id=tenant_id)
    if tool:
        structlog.contextvars.bind_contextvars(tool=tool)
    if client_id:
        structlog.contextvars.bind_contextvars(client_id=client_id)


def clear_request_context() -> None:
    """Clear request-scoped context."""
    structlog.contextvars.clear_contextvars()


def get_logger(name: str = "granveo") -> structlog.BoundLogger:
    """Get a structured logger instance."""
    return structlog.get_logger(name)


__all__ = [
    "redact_value",
    "redact_dict",
    "redact_processor",
    "setup_logging",
    "bind_request_context",
    "clear_request_context",
    "get_logger",
    "SENSITIVE_KEYS",
]
