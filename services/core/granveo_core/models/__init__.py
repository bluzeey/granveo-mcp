"""Canonical entity models for Granveo.

Per architecture section 7.1 - all 12 canonical entities.
"""

from __future__ import annotations

from django.db import models
from pgvector.django import VectorField

from granveo_core.models.base import TenantScopedManager as TenantScopedManager
from granveo_core.models.base import TenantScopedModel


class Workspace(models.Model):
    """Organization/Workspace entity.

    Every domain object belongs to exactly one workspace/tenant boundary.
    Per architecture section 7.1.
    """

    id_uuid = models.UUIDField(primary_key=True, editable=False, db_column="id")
    name = models.CharField(max_length=200)
    policy = models.JSONField(default=dict, blank=True)
    residency = models.CharField(max_length=10, null=True, blank=True)
    revision = models.PositiveBigIntegerField(default=0)
    lifecycle_status = models.CharField(
        max_length=20,
        choices=[
            ("active", "Active"),
            ("suspended", "Suspended"),
            ("archived", "Archived"),
            ("deleted", "Deleted"),
        ],
        default="active",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    ID_PREFIX = "ws_"

    class Meta:
        db_table = "workspaces"

    @property
    def id_str(self) -> str:
        return f"{self.ID_PREFIX}{self.id_uuid.hex}"


class WorkspaceMembership(models.Model):
    """Membership linking a user to a workspace with a role."""

    id_uuid = models.UUIDField(primary_key=True, editable=False, db_column="id")
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="memberships")
    actor_id = models.CharField(max_length=200, help_text="Issuer + subject identifier")
    role = models.CharField(
        max_length=20,
        choices=[
            ("owner", "Owner"),
            ("admin", "Admin"),
            ("editor", "Editor"),
            ("viewer", "Viewer"),
        ],
        default="viewer",
    )
    status = models.CharField(
        max_length=20,
        choices=[("active", "Active"), ("suspended", "Suspended"), ("revoked", "Revoked")],
        default="active",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "workspace_memberships"
        unique_together = ("workspace", "actor_id")
        indexes = [
            models.Index(fields=["actor_id", "status"]),
        ]


class Source(TenantScopedModel):
    """Source entity. Source identity is separate from mutable content versions.

    Per architecture section 7.1.
    """

    ID_PREFIX = "src_"

    type = models.CharField(
        max_length=20,
        choices=[
            ("url", "URL"),
            ("file", "File"),
            ("api", "API"),
            ("manual", "Manual"),
            ("web_page", "Web Page"),
            ("pdf", "PDF"),
            ("book", "Book"),
            ("journal", "Journal"),
            ("report", "Report"),
            ("dataset", "Dataset"),
        ],
    )
    canonical_uri = models.URLField(max_length=2000)
    title = models.CharField(max_length=500, null=True, blank=True)
    owner = models.CharField(max_length=500, null=True, blank=True)
    rights_status = models.CharField(
        max_length=20,
        choices=[
            ("open", "Open"),
            ("restricted", "Restricted"),
            ("paywalled", "Paywalled"),
            ("unknown", "Unknown"),
            ("user_provided", "User Provided"),
        ],
        default="unknown",
    )
    acquisition_method = models.CharField(max_length=200, null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=[
            ("active", "Active"),
            ("superseded", "Superseded"),
            ("deleted", "Deleted"),
            ("tombstoned", "Tombstoned"),
        ],
        default="active",
    )

    class Meta:
        db_table = "sources"
        indexes = [
            models.Index(fields=["workspace_id", "status"]),
            models.Index(fields=["workspace_id", "type"]),
        ]


class SourceVersion(TenantScopedModel):
    """Immutable snapshot of source content.

    Original bytes are immutable; later fetches create new versions.
    Per architecture section 7.1.
    """

    ID_PREFIX = "sv_"

    source = models.ForeignKey(Source, on_delete=models.CASCADE, related_name="versions")
    content_hash = models.CharField(max_length=71, help_text="sha256:hex")
    normalized_text_fingerprint = models.CharField(max_length=71, null=True, blank=True)
    retrieved_at = models.DateTimeField()
    valid_from = models.DateTimeField(null=True, blank=True)
    valid_to = models.DateTimeField(null=True, blank=True)
    object_key = models.CharField(max_length=500, help_text="S3-compatible storage key")
    object_size = models.BigIntegerField(null=True, blank=True)
    mime_type = models.CharField(max_length=200, null=True, blank=True)
    extractor_version = models.CharField(max_length=100)
    extraction_warnings = models.JSONField(default=list, blank=True)

    class Meta:
        db_table = "source_versions"
        indexes = [
            models.Index(fields=["workspace_id", "source_id"]),
            models.Index(fields=["content_hash"]),
        ]


class Chunk(TenantScopedModel):
    """Structure-aware chunk of a source version.

    Offsets resolve against one immutable source version.
    Per architecture section 7.1.
    """

    ID_PREFIX = "chk_"

    source_version = models.ForeignKey(
        SourceVersion, on_delete=models.CASCADE, related_name="chunks"
    )
    page = models.PositiveIntegerField(null=True, blank=True)
    section = models.CharField(max_length=500, null=True, blank=True)
    start_offset = models.PositiveIntegerField()
    end_offset = models.PositiveIntegerField()
    text = models.TextField(null=True, blank=True, help_text="Chunk text content for read path")
    text_hash = models.CharField(max_length=71)
    language = models.CharField(max_length=10, null=True, blank=True)
    extraction_confidence = models.FloatField(null=True, blank=True)
    chunker_version = models.CharField(max_length=100)
    embedding = VectorField(null=True, blank=True, dimensions=1536)

    class Meta:
        db_table = "chunks"
        indexes = [
            models.Index(fields=["workspace_id", "source_version_id"]),
            models.Index(fields=["text_hash"]),
        ]


class EntityNode(TenantScopedModel):
    """Entity node in the knowledge graph.

    Merges are reversible proposals and retain redirect lineage.
    Per architecture section 7.1.
    """

    ID_PREFIX = "ent_"

    canonical_name = models.CharField(max_length=500)
    type = models.CharField(
        max_length=20,
        choices=[
            ("person", "Person"),
            ("organization", "Organization"),
            ("location", "Location"),
            ("concept", "Concept"),
            ("event", "Event"),
            ("document", "Document"),
            ("policy", "Policy"),
            ("product", "Product"),
            ("metric", "Metric"),
            ("other", "Other"),
        ],
    )
    aliases = models.JSONField(default=list, blank=True)
    external_ids = models.JSONField(default=list, blank=True)
    description = models.TextField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=[
            ("active", "Active"),
            ("proposed", "Proposed"),
            ("merged", "Merged"),
            ("redirected", "Redirected"),
            ("tombstoned", "Tombstoned"),
        ],
        default="proposed",
    )
    redirect_to = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="redirects_from",
    )

    class Meta:
        db_table = "entity_nodes"
        indexes = [
            models.Index(fields=["workspace_id", "status"]),
            models.Index(fields=["workspace_id", "type"]),
            models.Index(fields=["workspace_id", "canonical_name"]),
        ]


class Claim(TenantScopedModel):
    """A normalized proposition extracted from or asserted against evidence.

    A verified claim has at least one valid evidence link.
    Per architecture section 7.1.
    """

    ID_PREFIX = "cl_"

    normalized_proposition = models.TextField(max_length=5000)
    entity_ids = models.JSONField(default=list, blank=True)
    status = models.CharField(
        max_length=20,
        choices=[
            ("verified", "Verified"),
            ("user_assertion", "User Assertion"),
            ("agent_hypothesis", "Agent Hypothesis"),
            ("disputed", "Disputed"),
            ("superseded", "Superseded"),
            ("rejected", "Rejected"),
        ],
        default="user_assertion",
    )
    temporal_scope = models.JSONField(default=dict, blank=True, null=True)
    extraction_confidence = models.FloatField(null=True, blank=True)

    class Meta:
        db_table = "claims"
        indexes = [
            models.Index(fields=["workspace_id", "status"]),
        ]


class Evidence(TenantScopedModel):
    """Evidence linking a claim to a specific chunk/span in a source version.

    Citation never floats free of source version.
    Per architecture section 7.1.
    """

    ID_PREFIX = "ev_"

    claim = models.ForeignKey(Claim, on_delete=models.CASCADE, related_name="evidence_items")
    chunk = models.ForeignKey(Chunk, on_delete=models.CASCADE, related_name="evidence_items")
    span_start = models.PositiveIntegerField(null=True, blank=True)
    span_end = models.PositiveIntegerField(null=True, blank=True)
    quotation_hash = models.CharField(max_length=71)
    quotation_text = models.TextField(null=True, blank=True)
    stance = models.CharField(
        max_length=20,
        choices=[
            ("supports", "Supports"),
            ("contradicts", "Contradicts"),
            ("qualifies", "Qualifies"),
            ("supersedes", "Supersedes"),
        ],
    )
    extractor = models.CharField(max_length=200)
    confidence = models.FloatField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=[
            ("active", "Active"),
            ("broken", "Broken"),
            ("superseded", "Superseded"),
        ],
        default="active",
    )

    class Meta:
        db_table = "evidence"
        indexes = [
            models.Index(fields=["workspace_id", "claim_id"]),
            models.Index(fields=["workspace_id", "chunk_id"]),
            models.Index(fields=["workspace_id", "stance"]),
        ]


class Relation(TenantScopedModel):
    """Typed edge between two entity nodes.

    Agent-created relations start proposed unless policy allows automatic acceptance.
    Per architecture section 7.1.
    """

    ID_PREFIX = "rel_"

    from_node = models.ForeignKey(
        EntityNode, on_delete=models.CASCADE, related_name="outgoing_relations"
    )
    to_node = models.ForeignKey(
        EntityNode, on_delete=models.CASCADE, related_name="incoming_relations"
    )
    type = models.CharField(max_length=100)
    provenance = models.JSONField(default=dict)
    confidence = models.FloatField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=[
            ("proposed", "Proposed"),
            ("accepted", "Accepted"),
            ("rejected", "Rejected"),
            ("superseded", "Superseded"),
            ("tombstoned", "Tombstoned"),
        ],
        default="proposed",
    )

    class Meta:
        db_table = "relations"
        indexes = [
            models.Index(fields=["workspace_id", "from_node_id"]),
            models.Index(fields=["workspace_id", "to_node_id"]),
            models.Index(fields=["workspace_id", "type"]),
            models.Index(fields=["workspace_id", "status"]),
        ]


class Synthesis(TenantScopedModel):
    """Rendered synthesis with structured claim/evidence references.

    Rendered text is derived from structured claim/evidence references.
    Per architecture section 7.1.
    """

    ID_PREFIX = "syn_"

    title = models.CharField(max_length=500, null=True, blank=True)
    sections = models.JSONField(default=list)
    claim_ids = models.JSONField(default=list, blank=True)
    citation_ids = models.JSONField(default=list, blank=True)
    unresolved_issues = models.JSONField(default=list, blank=True)
    version = models.PositiveIntegerField(default=1)

    class Meta:
        db_table = "syntheses"


class WorkflowRun(TenantScopedModel):
    """Durable workflow run.

    Run history is append-only; current state derives from valid transitions.
    Per architecture section 7.1 and 9.2.
    """

    ID_PREFIX = "run_"

    actor_id = models.CharField(max_length=200)
    client_id = models.CharField(max_length=100)
    workflow_definition = models.CharField(max_length=200)
    workflow_definition_version = models.CharField(max_length=100)
    input_snapshot = models.JSONField(default=dict)
    source_version_ids = models.JSONField(default=list, blank=True)
    policy_profile = models.CharField(max_length=50, default="standard_write")
    state = models.CharField(
        max_length=30,
        choices=[
            ("PENDING", "Pending"),
            ("RUNNING", "Running"),
            ("APPROVAL_REQUIRED", "Approval Required"),
            ("INPUT_REQUIRED", "Input Required"),
            ("CHECKPOINTED", "Checkpointed"),
            ("COMPLETED", "Completed"),
            ("CANCEL_REQUESTED", "Cancel Requested"),
            ("CANCELLED", "Cancelled"),
            ("BUDGET_EXCEEDED", "Budget Exceeded"),
            ("FAILED", "Failed"),
        ],
        default="PENDING",
    )
    budget = models.JSONField(default=dict)
    idempotency_key = models.CharField(max_length=200, null=True, blank=True)
    checkpoint = models.JSONField(default=dict, null=True, blank=True)
    prompt_version = models.CharField(max_length=100, null=True, blank=True)
    model_version = models.CharField(max_length=100, null=True, blank=True)
    tool_versions = models.JSONField(default=dict, null=True, blank=True)
    attempts = models.PositiveIntegerField(default=0)
    artifacts = models.JSONField(default=list, blank=True)
    partial_artifacts = models.JSONField(default=list, blank=True)
    error = models.JSONField(default=dict, null=True, blank=True)

    class Meta:
        db_table = "workflow_runs"
        indexes = [
            models.Index(fields=["workspace_id", "state"]),
            models.Index(fields=["workspace_id", "actor_id"]),
            models.Index(fields=["workspace_id", "idempotency_key"]),
        ]


class StepRun(TenantScopedModel):
    """Individual step within a workflow run. Per architecture section 7.1."""

    ID_PREFIX = "step_"

    workflow_run = models.ForeignKey(WorkflowRun, on_delete=models.CASCADE, related_name="steps")
    step_name = models.CharField(max_length=200)
    step_version = models.CharField(max_length=100, null=True, blank=True)
    state = models.CharField(
        max_length=20,
        choices=[
            ("pending", "Pending"),
            ("running", "Running"),
            ("completed", "Completed"),
            ("failed", "Failed"),
            ("skipped", "Skipped"),
            ("cancelled", "Cancelled"),
        ],
        default="pending",
    )
    input = models.JSONField(default=dict, null=True, blank=True)
    output = models.JSONField(default=dict, null=True, blank=True)
    error = models.JSONField(default=dict, null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    attempts = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "step_runs"
        indexes = [
            models.Index(fields=["workspace_id", "workflow_run_id"]),
        ]


class Approval(TenantScopedModel):
    """Approval for an exact reviewed effect.

    Approval applies only to the exact reviewed diff.
    Per architecture section 7.1 and 9.2.
    """

    ID_PREFIX = "apv_"

    actor_id = models.CharField(max_length=200)
    client_id = models.CharField(max_length=100, null=True, blank=True)
    scope = models.CharField(
        max_length=20,
        choices=[
            ("graph_patch", "Graph Patch"),
            ("source_ingest", "Source Ingest"),
            ("workflow_step", "Workflow Step"),
            ("egress", "Egress"),
            ("export", "Export"),
        ],
    )
    diff_hash = models.CharField(max_length=71)
    workflow_run = models.ForeignKey(
        WorkflowRun, on_delete=models.CASCADE, null=True, blank=True, related_name="approvals"
    )
    approval_token = models.CharField(max_length=200, null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    decision = models.CharField(
        max_length=20,
        choices=[
            ("pending", "Pending"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
            ("expired", "Expired"),
            ("consumed", "Consumed"),
        ],
        default="pending",
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    reason = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "approvals"
        indexes = [
            models.Index(fields=["workspace_id", "decision"]),
            models.Index(fields=["diff_hash"]),
        ]


class AuditEvent(models.Model):
    """Security-relevant audit event.

    All writes and policy decisions are reconstructable.
    Per architecture section 7.1 and 13.3.
    """

    id_uuid = models.UUIDField(primary_key=True, editable=False, db_column="id")
    workspace_id = models.UUIDField(null=True, db_index=True)
    actor_id = models.CharField(max_length=200)
    client_id = models.CharField(max_length=100, null=True, blank=True)
    tool = models.CharField(max_length=200, default="system")
    object_ref = models.CharField(max_length=500, null=True, blank=True, db_column="object")
    object_type = models.CharField(max_length=100, null=True, blank=True)
    object_id = models.CharField(max_length=200, null=True, blank=True)
    decision = models.CharField(
        max_length=20,
        choices=[
            ("allowed", "Allowed"),
            ("denied", "Denied"),
            ("denied_policy", "Denied Policy"),
            ("denied_scope", "Denied Scope"),
            ("denied_membership", "Denied Membership"),
            ("error", "Error"),
        ],
        default="allowed",
    )
    request_id = models.CharField(max_length=100, db_index=True)
    trace_id = models.CharField(max_length=100, null=True, blank=True)
    diff_hash = models.CharField(max_length=71, null=True, blank=True)
    resulting_revision = models.PositiveBigIntegerField(null=True, blank=True)
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    ID_PREFIX = "aud_"

    class Meta:
        db_table = "audit_events"
        indexes = [
            models.Index(fields=["workspace_id", "created_at"]),
            models.Index(fields=["actor_id", "created_at"]),
            models.Index(fields=["decision"]),
            models.Index(fields=["request_id"]),
        ]

    @property
    def id_str(self) -> str:
        return f"{self.ID_PREFIX}{self.id_uuid.hex}"


class IdempotencyRecord(models.Model):
    """Idempotency record for effectively-once writes.

    Per architecture section 13.1:
    Keyed by tenant + tool + key; same arguments replay terminal result;
    different arguments conflict.
    """

    id_uuid = models.UUIDField(primary_key=True, editable=False, db_column="id")
    workspace_id = models.UUIDField()
    tool = models.CharField(max_length=200)
    idempotency_key = models.CharField(max_length=200)
    args_hash = models.CharField(max_length=71, help_text="SHA-256 hash of arguments")
    result = models.JSONField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=[
            ("pending", "Pending"),
            ("completed", "Completed"),
            ("failed", "Failed"),
        ],
        default="pending",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "idempotency_records"
        unique_together = ("workspace_id", "tool", "idempotency_key")
        indexes = [
            models.Index(fields=["workspace_id", "tool", "idempotency_key"]),
        ]


class OutboxEvent(models.Model):
    """Transactional outbox for reliable event publishing.

    Per architecture section 13.1:
    Domain commit and event record in one transaction;
    idempotent consumers update indexes/workflows.
    """

    id_uuid = models.UUIDField(primary_key=True, editable=False, db_column="id")
    workspace_id = models.UUIDField(db_index=True)
    event_type = models.CharField(max_length=200)
    aggregate_type = models.CharField(max_length=100)
    aggregate_id = models.UUIDField()
    revision = models.PositiveBigIntegerField()
    payload = models.JSONField()
    published = models.BooleanField(default=False)
    published_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "outbox_events"
        indexes = [
            models.Index(fields=["published", "created_at"]),
            models.Index(fields=["workspace_id", "aggregate_type"]),
        ]
