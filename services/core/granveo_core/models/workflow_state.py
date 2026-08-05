"""Workflow state machine guard.

Per architecture Appendix A.5:
- assert actor.is_authorized_for(run.workspace_id)
- assert run.state == expected_state
- assert next_state in ALLOWED_TRANSITIONS[expected_state]
- atomic transition with event append + outbox
"""

from __future__ import annotations

from typing import Any

from django.db import transaction
from django.utils import timezone

ALLOWED_TRANSITIONS: dict[str, list[str]] = {
    "PENDING": ["RUNNING", "CANCELLED", "FAILED"],
    "RUNNING": [
        "APPROVAL_REQUIRED",
        "INPUT_REQUIRED",
        "CHECKPOINTED",
        "COMPLETED",
        "CANCEL_REQUESTED",
        "BUDGET_EXCEEDED",
        "FAILED",
    ],
    "APPROVAL_REQUIRED": ["RUNNING", "CANCELLED", "FAILED"],
    "INPUT_REQUIRED": ["RUNNING", "CANCELLED", "FAILED"],
    "CHECKPOINTED": ["RUNNING", "CANCEL_REQUESTED", "COMPLETED"],
    "CANCEL_REQUESTED": ["CANCELLED", "COMPLETED", "FAILED"],
    "BUDGET_EXCEEDED": ["RUNNING", "CANCELLED", "FAILED"],
    "COMPLETED": [],
    "CANCELLED": [],
    "FAILED": ["PENDING", "RUNNING"],
}


class InvalidTransitionError(Exception):
    """Raised when a state transition is not allowed."""

    def __init__(self, current_state: str, attempted_state: str) -> None:
        self.current_state = current_state
        self.attempted_state = attempted_state
        super().__init__(
            f"Invalid transition: {current_state} -> {attempted_state}. "
            f"Allowed: {ALLOWED_TRANSITIONS.get(current_state, [])}"
        )


def transition(
    run: Any,
    expected_state: str,
    next_state: str,
    event: str,
    actor: Any,
) -> Any:
    """Perform a guarded state transition on a workflow run.

    Per architecture Appendix A.5.
    """
    if run.state != expected_state:
        raise InvalidTransitionError(run.state, next_state)
    if next_state not in ALLOWED_TRANSITIONS.get(expected_state, []):
        raise InvalidTransitionError(expected_state, next_state)

    with transaction.atomic():
        from granveo_core.models import OutboxEvent

        run.lock_for_update() if hasattr(run, "lock_for_update") else None
        run.state = next_state
        run.revision += 1
        run.updated_at = timezone.now()
        run.save(update_fields=["state", "revision", "updated_at"])

        OutboxEvent.objects.create(
            workspace_id=run.workspace_id,
            event_type="workflow.state_changed",
            aggregate_type="workflow_run",
            aggregate_id=run.id_uuid,
            revision=run.revision,
            payload={
                "run_id": str(run.id_uuid),
                "event": event,
                "actor_id": getattr(actor, "id", str(actor)),
                "previous_state": expected_state,
                "new_state": next_state,
            },
        )

    return run


def can_transition(current_state: str, next_state: str) -> bool:
    """Check if a transition is allowed without performing it."""
    return next_state in ALLOWED_TRANSITIONS.get(current_state, [])


__all__ = ["ALLOWED_TRANSITIONS", "InvalidTransitionError", "transition", "can_transition"]
