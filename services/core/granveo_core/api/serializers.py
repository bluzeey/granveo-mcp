"""Serializers producing canonical JSON Schema wire shapes.

Per architecture section 7.1 and contracts package schemas.
All IDs are opaque stable prefixed strings (e.g. ent_..., cl_...).
Evidence uses nested span object; Relation uses from_node_id/to_node_id strings.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any
from uuid import UUID

from rest_framework import serializers


def to_prefixed_id(value: UUID | str | None, prefix: str) -> str | None:
    """Convert a UUID to a prefixed string ID (e.g. ent_0193...)."""
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return f"{prefix}{value.hex}"


def workspace_id_str(obj: Any) -> str | None:
    """Get workspace_id as a ws_ prefixed string."""
    ws_id = getattr(obj, "workspace_id", None)
    return to_prefixed_id(ws_id, "ws_")


class WorkspaceSerializer(serializers.Serializer):
    """Workspace entity per schemas/entities/workspace.json."""

    id = serializers.SerializerMethodField()
    name = serializers.CharField()
    policy = serializers.JSONField()
    residency = serializers.CharField(allow_null=True)
    revision = serializers.IntegerField()
    lifecycle_status = serializers.CharField()
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()

    def get_id(self, obj: Any) -> str:
        return obj.id_str


class EntityNodeSerializer(serializers.Serializer):
    """EntityNode per schemas/entities/entity-node.json."""

    id = serializers.SerializerMethodField()
    workspace_id = serializers.SerializerMethodField()
    canonical_name = serializers.CharField()
    type = serializers.CharField()
    aliases = serializers.JSONField()
    external_ids = serializers.JSONField()
    description = serializers.CharField(allow_null=True)
    status = serializers.CharField()
    redirect_to = serializers.SerializerMethodField()
    revision = serializers.IntegerField()
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()

    def get_id(self, obj: Any) -> str:
        return obj.id_str

    def get_workspace_id(self, obj: Any) -> str | None:
        return workspace_id_str(obj)

    def get_redirect_to(self, obj: Any) -> str | None:
        return to_prefixed_id(getattr(obj, "redirect_to_id", None), "ent_")


class ClaimSerializer(serializers.Serializer):
    """Claim per schemas/entities/claim.json."""

    id = serializers.SerializerMethodField()
    workspace_id = serializers.SerializerMethodField()
    normalized_proposition = serializers.CharField()
    entity_ids = serializers.JSONField()
    status = serializers.CharField()
    temporal_scope = serializers.JSONField(allow_null=True)
    extraction_confidence = serializers.FloatField(allow_null=True)
    evidence_count = serializers.SerializerMethodField()
    revision = serializers.IntegerField()
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()

    def get_id(self, obj: Any) -> str:
        return obj.id_str

    def get_workspace_id(self, obj: Any) -> str | None:
        return workspace_id_str(obj)

    def get_evidence_count(self, obj: Any) -> int:
        # Use prefetched count if available, otherwise query
        if hasattr(obj, "_evidence_count"):
            return obj._evidence_count
        return obj.evidence_items.count()


class EvidenceSerializer(serializers.Serializer):
    """Evidence per schemas/entities/evidence.json.

    Note: Django model has flat span_start/span_end; the wire format
    uses a nested span: {start_offset, end_offset}.
    """

    id = serializers.SerializerMethodField()
    workspace_id = serializers.SerializerMethodField()
    claim_id = serializers.SerializerMethodField()
    chunk_id = serializers.SerializerMethodField()
    span = serializers.SerializerMethodField()
    quotation_hash = serializers.CharField()
    quotation_text = serializers.CharField(allow_null=True)
    stance = serializers.CharField()
    extractor = serializers.CharField()
    confidence = serializers.FloatField(allow_null=True)
    status = serializers.CharField()
    revision = serializers.IntegerField()
    created_at = serializers.DateTimeField()

    def get_id(self, obj: Any) -> str:
        return obj.id_str

    def get_workspace_id(self, obj: Any) -> str | None:
        return workspace_id_str(obj)

    def get_claim_id(self, obj: Any) -> str | None:
        return to_prefixed_id(getattr(obj, "claim_id", None), "cl_")

    def get_chunk_id(self, obj: Any) -> str | None:
        return to_prefixed_id(getattr(obj, "chunk_id", None), "chk_")

    def get_span(self, obj: Any) -> Mapping[str, int | None]:
        return {
            "start_offset": getattr(obj, "span_start", None),
            "end_offset": getattr(obj, "span_end", None),
        }


class RelationSerializer(serializers.Serializer):
    """Relation per schemas/entities/relation.json.

    Note: Django model uses from_node/to_node FK names; wire format
    uses from_node_id/to_node_id prefixed strings.
    """

    id = serializers.SerializerMethodField()
    workspace_id = serializers.SerializerMethodField()
    from_node_id = serializers.SerializerMethodField()
    to_node_id = serializers.SerializerMethodField()
    type = serializers.CharField()
    provenance = serializers.JSONField()
    confidence = serializers.FloatField(allow_null=True)
    status = serializers.CharField()
    revision = serializers.IntegerField()
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()

    def get_id(self, obj: Any) -> str:
        return obj.id_str

    def get_workspace_id(self, obj: Any) -> str | None:
        return workspace_id_str(obj)

    def get_from_node_id(self, obj: Any) -> str | None:
        return to_prefixed_id(getattr(obj, "from_node_id", None), "ent_")

    def get_to_node_id(self, obj: Any) -> str | None:
        return to_prefixed_id(getattr(obj, "to_node_id", None), "ent_")


class SourceSerializer(serializers.Serializer):
    """Source per schemas/entities/source.json."""

    id = serializers.SerializerMethodField()
    workspace_id = serializers.SerializerMethodField()
    type = serializers.CharField()
    canonical_uri = serializers.CharField()
    title = serializers.CharField(allow_null=True)
    owner = serializers.CharField(allow_null=True)
    rights_status = serializers.CharField()
    acquisition_method = serializers.CharField(allow_null=True)
    revision = serializers.IntegerField()
    status = serializers.CharField()
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()

    def get_id(self, obj: Any) -> str:
        return obj.id_str

    def get_workspace_id(self, obj: Any) -> str | None:
        return workspace_id_str(obj)


class SourceVersionSerializer(serializers.Serializer):
    """SourceVersion per schemas/entities/source-version.json."""

    id = serializers.SerializerMethodField()
    workspace_id = serializers.SerializerMethodField()
    source_id = serializers.SerializerMethodField()
    content_hash = serializers.CharField()
    normalized_text_fingerprint = serializers.CharField(allow_null=True)
    retrieved_at = serializers.DateTimeField()
    valid_from = serializers.DateTimeField(allow_null=True)
    valid_to = serializers.DateTimeField(allow_null=True)
    object_key = serializers.CharField()
    object_size = serializers.IntegerField(allow_null=True)
    mime_type = serializers.CharField(allow_null=True)
    extractor_version = serializers.CharField()
    extraction_warnings = serializers.JSONField()
    revision = serializers.IntegerField()
    created_at = serializers.DateTimeField()

    def get_id(self, obj: Any) -> str:
        return obj.id_str

    def get_workspace_id(self, obj: Any) -> str | None:
        return workspace_id_str(obj)

    def get_source_id(self, obj: Any) -> str | None:
        return to_prefixed_id(getattr(obj, "source_id", None), "src_")


class ChunkSerializer(serializers.Serializer):
    """Chunk per schemas/entities/chunk.json."""

    id = serializers.SerializerMethodField()
    workspace_id = serializers.SerializerMethodField()
    source_version_id = serializers.SerializerMethodField()
    page = serializers.IntegerField(allow_null=True)
    section = serializers.CharField(allow_null=True)
    start_offset = serializers.IntegerField()
    end_offset = serializers.IntegerField()
    text_hash = serializers.CharField()
    text = serializers.CharField(allow_null=True)
    language = serializers.CharField(allow_null=True)
    extraction_confidence = serializers.FloatField(allow_null=True)
    chunker_version = serializers.CharField()
    revision = serializers.IntegerField()
    created_at = serializers.DateTimeField()

    def get_id(self, obj: Any) -> str:
        return obj.id_str

    def get_workspace_id(self, obj: Any) -> str | None:
        return workspace_id_str(obj)

    def get_source_version_id(self, obj: Any) -> str | None:
        return to_prefixed_id(getattr(obj, "source_version_id", None), "sv_")


class WorkflowRunSerializer(serializers.Serializer):
    """WorkflowRun status per schemas/workflows/workflow-status.json (Appendix A.4)."""

    run_id = serializers.SerializerMethodField()
    state = serializers.CharField()
    progress = serializers.SerializerMethodField()
    budget = serializers.SerializerMethodField()
    pending = serializers.SerializerMethodField()
    partial_artifacts = serializers.JSONField()
    recommended_poll_after_ms = serializers.IntegerField(allow_null=True)
    error = serializers.JSONField(allow_null=True)

    def get_run_id(self, obj: Any) -> str:
        return obj.id_str

    def get_progress(self, obj: Any) -> Mapping[str, Any] | None:
        completed = obj.steps.filter(state="completed").count()
        total = obj.steps.count()
        return {
            "completed_steps": completed,
            "total_steps": total if total > 0 else 1,
            "message": obj.state,
        }

    def get_budget(self, obj: Any) -> Mapping[str, Any] | None:
        budget = obj.budget or {}
        return {
            "tool_calls": budget.get("tool_calls", 0),
            "max_tool_calls": budget.get("max_tool_calls"),
            "observed_cost": budget.get("observed_cost", 0),
            "currency": budget.get("currency"),
        }

    def get_pending(self, obj: Any) -> Mapping[str, Any] | None:
        if obj.state == "APPROVAL_REQUIRED":
            approvals = obj.approvals.filter(decision="pending")
            if approvals.exists():
                apv = approvals.first()
                return {
                    "type": "approval",
                    "diff_hash": apv.diff_hash,
                    "expires_at": apv.expires_at,
                    "resource_uri": f"https://app.granveo.com/w/{obj.workspace_id.hex}/workflows/{obj.id_str}",
                }
        if obj.state == "INPUT_REQUIRED":
            return {"type": "input"}
        return None


class CitationSerializer(serializers.Serializer):
    """Citation per schemas/envelopes/citation.json."""

    evidence_id = serializers.CharField()
    source_version_id = serializers.CharField()
    resource_uri = serializers.CharField()
    claim_id = serializers.CharField(allow_null=True)
    page = serializers.IntegerField(allow_null=True)
    section = serializers.CharField(allow_null=True)
    start_offset = serializers.IntegerField(allow_null=True)
    end_offset = serializers.IntegerField(allow_null=True)
    quote_hash = serializers.CharField(allow_null=True)
    stance = serializers.CharField(allow_null=True)
    source_title = serializers.CharField(allow_null=True)
    source_author = serializers.CharField(allow_null=True)
    capture_date = serializers.CharField(allow_null=True)
    original_url = serializers.CharField(allow_null=True)
    extraction_warning = serializers.CharField(allow_null=True)


class WarningSerializer(serializers.Serializer):
    """Warning per schemas/envelopes/warning.json."""

    code = serializers.CharField()
    message = serializers.CharField()
    details = serializers.JSONField(allow_null=True)


class ResultEnvelopeSerializer(serializers.Serializer):
    """StandardResultEnvelope per schemas/envelopes/result.json (Appendix A.2)."""

    request_id = serializers.CharField()
    workspace_id = serializers.CharField(allow_null=True)
    workspace_revision = serializers.IntegerField()
    data = serializers.JSONField()
    citations = serializers.JSONField()
    warnings = serializers.JSONField()
    next_cursor = serializers.CharField(allow_null=True)
    index_revision = serializers.IntegerField(allow_null=True)
    trace_id = serializers.CharField(allow_null=True)


def make_envelope(
    request_id: str,
    workspace_id: str | None,
    workspace_revision: int,
    data: dict[str, Any],
    citations: list[dict] | None = None,
    warnings: list[dict] | None = None,
    next_cursor: str | None = None,
    index_revision: int | None = None,
    trace_id: str | None = None,
) -> dict[str, Any]:
    """Build a StandardResultEnvelope dict."""
    return {
        "request_id": request_id,
        "workspace_id": workspace_id,
        "workspace_revision": workspace_revision,
        "data": data,
        "citations": citations or [],
        "warnings": warnings or [],
        "next_cursor": next_cursor,
        "index_revision": index_revision,
        "trace_id": trace_id,
    }


__all__ = [
    "to_prefixed_id",
    "workspace_id_str",
    "WorkspaceSerializer",
    "EntityNodeSerializer",
    "ClaimSerializer",
    "EvidenceSerializer",
    "RelationSerializer",
    "SourceSerializer",
    "SourceVersionSerializer",
    "ChunkSerializer",
    "WorkflowRunSerializer",
    "CitationSerializer",
    "WarningSerializer",
    "ResultEnvelopeSerializer",
    "make_envelope",
]
