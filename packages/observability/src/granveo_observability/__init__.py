"""Granveo observability package - trace, audit, and redaction conventions."""

from granveo_observability.audit import AuditDecision, AuditEvent, create_audit_event
from granveo_observability.logging import (
    bind_request_context,
    clear_request_context,
    get_logger,
    redact_dict,
    redact_processor,
    redact_value,
    setup_logging,
)
from granveo_observability.telemetry import (
    create_span,
    get_meter,
    get_tracer,
    setup_metrics,
    setup_tracing,
)

__all__ = [
    # Telemetry
    "setup_tracing",
    "setup_metrics",
    "get_tracer",
    "get_meter",
    "create_span",
    # Logging
    "setup_logging",
    "get_logger",
    "bind_request_context",
    "clear_request_context",
    "redact_value",
    "redact_dict",
    "redact_processor",
    # Audit
    "AuditEvent",
    "AuditDecision",
    "create_audit_event",
]
