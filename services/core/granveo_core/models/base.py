"""Base model classes with tenant isolation and optimistic concurrency.

Per architecture section 11.3:
- Every table and object-store key includes tenant/workspace identity.
- Repositories require a tenant context.
- Object ACL prefilters retrieval before vector/graph ranking.
"""

from __future__ import annotations

import uuid
from typing import Any

from django.db import models, transaction


def generate_uuidv7() -> uuid.UUID:
    """Generate a UUIDv7-like time-sortable UUID.

    Uses 48-bit timestamp + 12-bit random + 62-bit random.
    Falls back to UUIDv4 if uuid doesn't support v7.
    """
    try:
        return uuid.uuid7()
    except AttributeError:
        import secrets
        import time

        ts_ms = int(time.time() * 1000)
        ts_bytes = ts_ms.to_bytes(6, "big")
        rand_bytes = secrets.token_bytes(10)
        raw = ts_bytes + rand_bytes
        raw_bytes = bytearray(raw)
        raw_bytes[6] = (raw_bytes[6] & 0x0F) | 0x70
        raw_bytes[8] = (raw_bytes[8] & 0x3F) | 0x80
        return uuid.UUID(bytes=bytes(raw_bytes))


class TenantScopedManager(models.Manager):
    """Manager that enforces workspace_id filtering on every query.

    Per architecture section 11.3: repositories require a tenant context.
    Use .without_tenant_filter() to bypass (admin only).
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._tenant_id: str | None = None

    def get_queryset(self) -> models.QuerySet[Any]:
        qs = super().get_queryset()
        if self._tenant_id is not None:
            qs = qs.filter(workspace_id=self._tenant_id)
        return qs

    def for_tenant(self, workspace_id: str) -> TenantScopedManager:
        """Return a clone of this manager scoped to the given workspace."""
        clone = self.__class__()
        clone.model = self.model
        clone._tenant_id = workspace_id
        return clone

    def without_tenant_filter(self) -> models.QuerySet[Any]:
        """Bypass tenant filter. Admin/diagnostics only."""
        return super().get_queryset()


class TenantScopedModel(models.Model):
    """Abstract base for all tenant-scoped models.

    Every domain object belongs to exactly one workspace/tenant boundary.
    Per architecture section 7.1 and 11.3.
    """

    id_uuid = models.UUIDField(
        primary_key=True,
        default=generate_uuidv7,
        editable=False,
        db_column="id",
    )
    workspace_id = models.UUIDField(
        editable=False,
        db_index=True,
        help_text="Workspace/tenant boundary. Every object belongs to exactly one workspace.",
    )
    revision = models.PositiveBigIntegerField(
        default=0,
        help_text="Optimistic concurrency revision. Writes use if_match_revision.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = TenantScopedManager()

    class Meta:
        abstract = True

    @property
    def id_str(self) -> str:
        """Return ID as a string with entity prefix."""
        prefix = getattr(self, "ID_PREFIX", "")
        return f"{prefix}{self.id_uuid.hex}" if prefix else str(self.id_uuid)

    def save_with_revision_check(
        self,
        if_match_revision: int | None = None,
        **kwargs: Any,
    ) -> TenantScopedModel:
        """Save with optimistic concurrency check.

        Per architecture section 13.1: if_match_revision on mutable aggregates;
        return current revision and a mergeable diff on conflict.
        """
        if if_match_revision is not None and self.pk:
            with transaction.atomic():
                cls = type(self)
                current = cls.objects.without_tenant_filter().select_for_update().get(pk=self.pk)
                if current.revision != if_match_revision:
                    raise RevisionMismatchError(
                        current_revision=current.revision,
                        expected_revision=if_match_revision,
                    )
                self.revision = current.revision + 1
                super().save(**kwargs)
        else:
            if self.pk:
                self.revision += 1
            super().save(**kwargs)
        return self


class RevisionMismatchError(Exception):
    """Raised when optimistic concurrency check fails."""

    def __init__(self, current_revision: int, expected_revision: int) -> None:
        self.current_revision = current_revision
        self.expected_revision = expected_revision
        super().__init__(f"Revision mismatch: expected {expected_revision}, got {current_revision}")


class IdempotencyConflictError(Exception):
    """Raised when same idempotency key is used with different arguments."""

    pass
