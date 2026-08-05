"""Audit event formatting.

Per architecture section 13.3:
- Audit event: Who/which client requested what, object/version, policy result,
  preview/diff hash, approval, resulting revision.
- Security-relevant reads and all writes are reconstructable.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Literal

from granveo_contracts.ids import generate_id

AuditDecision = Literal[
    "allowed", "denied", "denied_policy", "denied_scope", "denied_membership", "error"
]


@dataclass
class AuditEvent:
    """Security-relevant audit event."""

    id: str
    workspace_id: str | None
    actor_id: str
    client_id: str | None = None
    tool: str = "system"
    object: str | None = None
    object_type: str | None = None
    object_id: str | None = None
    decision: AuditDecision = "allowed"
    request_id: str = ""
    trace_id: str | None = None
    diff_hash: str | None = None
    resulting_revision: int | None = None
    details: dict[str, Any] = field(default_factory=dict)
    created_at: str = field(
        default_factory=lambda: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    )

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "id": self.id,
            "workspace_id": self.workspace_id,
            "actor_id": self.actor_id,
            "tool": self.tool,
            "decision": self.decision,
            "request_id": self.request_id,
            "created_at": self.created_at,
        }
        optional = [
            "client_id",
            "object",
            "object_type",
            "object_id",
            "trace_id",
            "diff_hash",
            "resulting_revision",
            "details",
        ]
        for key in optional:
            val = getattr(self, key)
            if val is not None:
                d[key] = val
        return d


def create_audit_event(
    workspace_id: str | None,
    actor_id: str,
    *,
    client_id: str | None = None,
    tool: str = "system",
    object_ref: str | None = None,
    object_type: str | None = None,
    object_id: str | None = None,
    decision: AuditDecision = "allowed",
    request_id: str = "",
    trace_id: str | None = None,
    diff_hash: str | None = None,
    resulting_revision: int | None = None,
    details: dict[str, Any] | None = None,
) -> AuditEvent:
    """Create a security-relevant audit event.

    All writes and policy decisions should be logged as audit events.
    Security-relevant reads are sampled.
    """
    return AuditEvent(
        id=generate_id("audit_event"),
        workspace_id=workspace_id,
        actor_id=actor_id,
        client_id=client_id,
        tool=tool,
        object=object_ref,
        object_type=object_type,
        object_id=object_id,
        decision=decision,
        request_id=request_id,
        trace_id=trace_id,
        diff_hash=diff_hash,
        resulting_revision=resulting_revision,
        details=details or {},
    )


__all__ = ["AuditEvent", "AuditDecision", "create_audit_event"]
