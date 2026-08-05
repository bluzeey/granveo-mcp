"""Audit event hook for read operations.

Per architecture section 13.2:
- Audit coverage: 100% writes and policy decisions; sample ordinary low-risk reads;
  log all sensitive reads.

Per architecture section 13.3:
- Audit event: who/which client requested what, object/version, policy result,
  resulting revision.
"""

from __future__ import annotations

import random
from contextlib import suppress

from django.conf import settings

from granveo_core.middleware import Principal
from granveo_core.models import AuditEvent


def log_read_audit(
    principal: Principal,
    tool_name: str,
    workspace_id: str | None = None,
    object_ref: str | None = None,
    object_type: str | None = None,
    object_id: str | None = None,
    decision: str = "allowed",
    request_id: str = "",
    trace_id: str | None = None,
    sensitive: bool = False,
) -> AuditEvent | None:
    """Log a read operation audit event.

    Per architecture section 13.2:
    - R0 ordinary reads: sampled at AUDIT_READ_SAMPLE_RATE
    - Sensitive reads (restricted rights, policy decisions): always logged

    Returns the created AuditEvent, or None if the read was sampled out.
    """
    if not sensitive:
        sample_rate = getattr(settings, "AUDIT_READ_SAMPLE_RATE", 0.1)
        if random.random() > sample_rate:
            return None

    import uuid

    ws_uuid = None
    if workspace_id:
        with suppress(ValueError, AttributeError):
            ws_uuid = uuid.UUID(workspace_id) if isinstance(workspace_id, str) else workspace_id

    return AuditEvent.objects.create(
        id_uuid=uuid.uuid4(),
        workspace_id=ws_uuid,
        actor_id=principal.actor_id,
        client_id=principal.client_id,
        tool=tool_name,
        object_ref=object_ref,
        object_type=object_type,
        object_id=object_id,
        decision=decision,
        request_id=request_id,
        trace_id=trace_id,
    )


__all__ = ["log_read_audit"]
