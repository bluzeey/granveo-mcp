"""DRF API views for read-only MCP tools.

Per architecture section 3.1 request path:
3. The domain API checks tenant membership, object ACL, tool risk policy,
   idempotency, revision preconditions, and budget.
4. Read tools use hybrid retrieval.

Per architecture section 11.2 authorization order:
- Step 4: Authorize workspace membership and status.
- Step 5: Authorize object/row access and sensitivity labels.
- Step 7: Execute using a tenant-scoped repository and write an audit decision.

All views return StandardResultEnvelope JSON (Appendix A.2).
"""

from __future__ import annotations

import uuid
from typing import Any

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from granveo_core.api.audit import log_read_audit
from granveo_core.api.graph import (
    get_node_with_neighborhood_counts,
    graph_neighborhood,
    read_source_version,
)
from granveo_core.api.retrieval import hybrid_search
from granveo_core.api.serializers import (
    EvidenceSerializer,
    WorkflowRunSerializer,
    make_envelope,
)
from granveo_core.middleware import (
    AuthenticationRequiredError,
    get_principal,
    get_tenant_context,
    require_principal,
)
from granveo_core.models import (
    Evidence,
    SourceVersion,
    WorkflowRun,
    Workspace,
    WorkspaceMembership,
)


def _error_response(
    error_code: str,
    message: str,
    request_id: str = "",
    retryable: bool = False,
    safe_state: str = "No write performed",
    http_status: int = 400,
) -> Response:
    """Build an error response in UniversalErrorContract format (section 14.1)."""
    return Response(
        {
            "error_code": error_code,
            "message": message,
            "retryable": retryable,
            "safe_state": safe_state,
            "request_id": request_id,
            "run_id": None,
            "required_action": None,
        },
        status=http_status,
    )


def _get_request_id(request: Any) -> str:
    ctx = get_tenant_context(request)
    return ctx.request_id if ctx else ""


def _resolve_workspace_id(request: Any, workspace_id_str: str | None) -> uuid.UUID | None:
    """Resolve and validate workspace_id string to UUID.

    Per case A05: never trust workspace_id from the model.
    The workspace_id is validated against the principal's memberships.
    """
    if not workspace_id_str:
        return None

    try:
        ws_uuid = uuid.UUID(workspace_id_str.replace("ws_", ""))
    except (ValueError, AttributeError):
        return None

    # Validate membership (section 11.2 step 4)
    principal = get_principal(request)
    if principal is None:
        return None

    from django.conf import settings

    if getattr(settings, "TRUST_INTERNAL_HEADERS", False):
        return ws_uuid

    has_membership = WorkspaceMembership.objects.filter(
        workspace_id=ws_uuid,
        actor_id=principal.actor_id,
        status="active",
    ).exists()
    return ws_uuid if has_membership else None


def _check_workspace_access(request: Any, workspace_id_str: str) -> Response | uuid.UUID:
    """Check workspace access and return UUID or error Response."""
    ws_uuid = _resolve_workspace_id(request, workspace_id_str)
    if ws_uuid is None:
        return _error_response(
            "AUTHORIZATION_DENIED",
            "Workspace not found or access denied",
            _get_request_id(request),
            http_status=403,
        )
    return ws_uuid


@api_view(["GET"])
@permission_classes([AllowAny])
def workspace_list_view(request: Any) -> Response:
    """List workspaces the actor can currently use.

    Per architecture section 6.1: workspace_list, Risk tier R0.
    """
    try:
        principal = require_principal(request)
    except AuthenticationRequiredError:
        return _error_response(
            "AUTHENTICATION_REQUIRED",
            "Authentication required",
            http_status=401,
        )

    limit = min(int(request.GET.get("limit", 20)), 100)
    cursor = request.GET.get("cursor")

    memberships = WorkspaceMembership.objects.filter(
        actor_id=principal.actor_id,
        status="active",
    ).select_related("workspace")

    memberships = memberships.filter(workspace__lifecycle_status="active")

    offset = int(cursor) if cursor else 0
    memberships = memberships[offset : offset + limit + 1]

    items: list[dict[str, Any]] = []
    for m in memberships[:limit]:
        ws = m.workspace
        items.append(
            {
                "id": ws.id_str,
                "name": ws.name,
                "policy": ws.policy,
                "residency": ws.residency,
                "revision": ws.revision,
                "lifecycle_status": ws.lifecycle_status,
                "role": m.role,
            }
        )

    next_cursor = str(offset + limit) if len(memberships) > limit else None

    log_read_audit(
        principal=principal,
        tool_name="workspace_list",
        request_id=_get_request_id(request),
    )

    return Response(
        make_envelope(
            request_id=_get_request_id(request),
            workspace_id=None,
            workspace_revision=0,
            data={"items": items},
            next_cursor=next_cursor,
        )
    )


@api_view(["POST"])
@permission_classes([AllowAny])
def knowledge_search_view(request: Any) -> Response:
    """Hybrid search with filters, score components, evidence snippets, and resource links.

    Per architecture section 6.1: knowledge_search, Risk tier R1.
    Per architecture section 8.1: ACL-first hybrid retrieval.
    """
    try:
        principal = require_principal(request)
    except AuthenticationRequiredError:
        return _error_response(
            "AUTHENTICATION_REQUIRED",
            "Authentication required",
            http_status=401,
        )

    workspace_id_str = request.data.get("workspace_id")
    ws_result = _check_workspace_access(request, workspace_id_str)
    if isinstance(ws_result, Response):
        return ws_result
    workspace_id = ws_result

    query = request.data.get("query", "")
    if not query or len(query) > 4000:
        return _error_response(
            "VALIDATION_ERROR",
            "query is required and must be 1-4000 characters",
            _get_request_id(request),
        )

    filters = request.data.get("filters", {})
    limit = min(int(request.data.get("limit", 12)), 50)
    cursor = request.data.get("cursor")

    results, warnings, next_cursor, index_revision = hybrid_search(
        workspace_id=workspace_id,
        query=query,
        filters=filters,
        limit=limit,
        cursor=cursor,
    )

    items: list[dict[str, Any]] = []
    citations: list[dict[str, Any]] = []
    for r in results:
        items.append(
            {
                "chunk_id": r.chunk_id,
                "source_version_id": r.source_version_id,
                "text": r.text[:500],
                "page": r.page,
                "section": r.section,
                "start_offset": r.start_offset,
                "end_offset": r.end_offset,
                "score_components": r.score_components,
                "resource_uri": f"https://app.granveo.com/w/{workspace_id.hex}/sources/_/versions/{r.source_version_id}",
            }
        )
        citations.append(
            {
                "evidence_id": None,
                "source_version_id": r.source_version_id,
                "resource_uri": f"https://app.granveo.com/w/{workspace_id.hex}/sources/_/versions/{r.source_version_id}",
                "page": r.page,
                "start_offset": r.start_offset,
                "end_offset": r.end_offset,
                "quote_hash": r.text_hash if r.text_hash.startswith("sha256:") else None,
            }
        )

    try:
        ws = Workspace.objects.get(id_uuid=workspace_id)
        ws_revision = ws.revision
    except Workspace.DoesNotExist:
        ws_revision = 0

    log_read_audit(
        principal=principal,
        tool_name="knowledge_search",
        workspace_id=str(workspace_id),
        request_id=_get_request_id(request),
    )

    return Response(
        make_envelope(
            request_id=_get_request_id(request),
            workspace_id=f"ws_{workspace_id.hex}",
            workspace_revision=ws_revision,
            data={"items": items, "query": query, "filters": filters},
            citations=citations,
            warnings=warnings,
            next_cursor=next_cursor,
            index_revision=index_revision,
        )
    )


@api_view(["GET"])
@permission_classes([AllowAny])
def node_get_view(request: Any, node_id: str) -> Response:
    """Fetch one node, version, permissions, and concise neighborhood counts.

    Per architecture section 6.1: node_get, Risk tier R0.
    """
    try:
        principal = require_principal(request)
    except AuthenticationRequiredError:
        return _error_response(
            "AUTHENTICATION_REQUIRED",
            "Authentication required",
            http_status=401,
        )

    workspace_id_str = request.GET.get("workspace_id")
    ws_result = _check_workspace_access(request, workspace_id_str)
    if isinstance(ws_result, Response):
        return ws_result
    workspace_id = ws_result

    try:
        node_uuid = uuid.UUID(node_id.replace("ent_", ""))
    except ValueError:
        return _error_response(
            "VALIDATION_ERROR",
            "Invalid node_id format",
            _get_request_id(request),
            http_status=404,
        )

    node_data = get_node_with_neighborhood_counts(workspace_id, node_uuid)
    if node_data is None:
        return _error_response(
            "NOT_FOUND",
            "Node not found",
            _get_request_id(request),
            http_status=404,
        )

    log_read_audit(
        principal=principal,
        tool_name="node_get",
        workspace_id=str(workspace_id),
        object_ref=node_id,
        object_type="entity_node",
        object_id=node_id,
        request_id=_get_request_id(request),
    )

    return Response(
        make_envelope(
            request_id=_get_request_id(request),
            workspace_id=f"ws_{workspace_id.hex}",
            workspace_revision=0,
            data={"node": node_data},
        )
    )


@api_view(["POST"])
@permission_classes([AllowAny])
def graph_neighborhood_view(request: Any) -> Response:
    """Return a bounded, paginated subgraph around seed nodes.

    Per architecture section 6.1: graph_neighborhood_get, Risk tier R0.
    """
    try:
        principal = require_principal(request)
    except AuthenticationRequiredError:
        return _error_response(
            "AUTHENTICATION_REQUIRED",
            "Authentication required",
            http_status=401,
        )

    workspace_id_str = request.data.get("workspace_id")
    ws_result = _check_workspace_access(request, workspace_id_str)
    if isinstance(ws_result, Response):
        return ws_result
    workspace_id = ws_result

    seed_node_ids_raw = request.data.get("seed_node_ids", [])
    if not seed_node_ids_raw:
        return _error_response(
            "VALIDATION_ERROR",
            "seed_node_ids is required (1-20 IDs)",
            _get_request_id(request),
        )

    seed_uuids: list[uuid.UUID] = []
    for nid in seed_node_ids_raw[:20]:
        try:
            seed_uuids.append(uuid.UUID(str(nid).replace("ent_", "")))
        except ValueError:
            continue

    if not seed_uuids:
        return _error_response(
            "VALIDATION_ERROR",
            "No valid seed_node_ids provided",
            _get_request_id(request),
        )

    max_depth = min(int(request.data.get("max_depth", 1)), 3)
    max_nodes = min(int(request.data.get("max_nodes", 50)), 300)
    relation_types = request.data.get("relation_types")
    status_filter = request.data.get("status_filter", ["accepted", "proposed"])

    result = graph_neighborhood(
        workspace_id=workspace_id,
        seed_node_ids=seed_uuids,
        max_depth=max_depth,
        max_nodes=max_nodes,
        relation_types=relation_types,
        status_filter=status_filter,
    )

    log_read_audit(
        principal=principal,
        tool_name="graph_neighborhood_get",
        workspace_id=str(workspace_id),
        request_id=_get_request_id(request),
    )

    return Response(
        make_envelope(
            request_id=_get_request_id(request),
            workspace_id=f"ws_{workspace_id.hex}",
            workspace_revision=0,
            data=result.to_dict(),
        )
    )


@api_view(["GET"])
@permission_classes([AllowAny])
def source_read_view(request: Any, source_version_id: str) -> Response:
    """Read a source version, page/offset range, extraction warnings, and citations.

    Per architecture section 6.1: source_read, Risk tier R0.
    """
    try:
        principal = require_principal(request)
    except AuthenticationRequiredError:
        return _error_response(
            "AUTHENTICATION_REQUIRED",
            "Authentication required",
            http_status=401,
        )

    workspace_id_str = request.GET.get("workspace_id")
    ws_result = _check_workspace_access(request, workspace_id_str)
    if isinstance(ws_result, Response):
        return ws_result
    workspace_id = ws_result

    try:
        sv_uuid = uuid.UUID(source_version_id.replace("sv_", ""))
    except ValueError:
        return _error_response(
            "VALIDATION_ERROR",
            "Invalid source_version_id format",
            _get_request_id(request),
            http_status=404,
        )

    page = request.GET.get("page")
    start_offset = request.GET.get("start_offset")
    end_offset = request.GET.get("end_offset")
    max_chars = min(int(request.GET.get("max_chars", 10000)), 50000)

    result = read_source_version(
        workspace_id=workspace_id,
        source_version_id=sv_uuid,
        page=int(page) if page else None,
        start_offset=int(start_offset) if start_offset else None,
        end_offset=int(end_offset) if end_offset else None,
        max_chars=max_chars,
    )

    if result is None:
        return _error_response(
            "NOT_FOUND",
            "Source version not found",
            _get_request_id(request),
            http_status=404,
        )

    sensitive = False
    try:
        sv = SourceVersion.objects.for_tenant(workspace_id).get(id_uuid=sv_uuid)
        if sv.source.rights_status in ("restricted", "paywalled"):
            sensitive = True
    except SourceVersion.DoesNotExist:
        pass

    log_read_audit(
        principal=principal,
        tool_name="source_read",
        workspace_id=str(workspace_id),
        object_ref=source_version_id,
        object_type="source_version",
        object_id=source_version_id,
        request_id=_get_request_id(request),
        sensitive=sensitive,
    )

    return Response(
        make_envelope(
            request_id=_get_request_id(request),
            workspace_id=f"ws_{workspace_id.hex}",
            workspace_revision=0,
            data=result,
        )
    )


@api_view(["POST"])
@permission_classes([AllowAny])
def claim_evidence_view(request: Any) -> Response:
    """Return supporting, contradicting, and qualifying evidence for claims.

    Per architecture section 6.1: claim_evidence_get, Risk tier R0.
    """
    try:
        principal = require_principal(request)
    except AuthenticationRequiredError:
        return _error_response(
            "AUTHENTICATION_REQUIRED",
            "Authentication required",
            http_status=401,
        )

    workspace_id_str = request.data.get("workspace_id")
    ws_result = _check_workspace_access(request, workspace_id_str)
    if isinstance(ws_result, Response):
        return ws_result
    workspace_id = ws_result

    claim_ids_raw = request.data.get("claim_ids", [])
    if not claim_ids_raw:
        return _error_response(
            "VALIDATION_ERROR",
            "claim_ids is required (1-50 IDs)",
            _get_request_id(request),
        )

    claim_uuids: list[uuid.UUID] = []
    for cid in claim_ids_raw[:50]:
        try:
            claim_uuids.append(uuid.UUID(str(cid).replace("cl_", "")))
        except ValueError:
            continue

    stance_filter = request.data.get("stance_filter")
    evidence_qs = Evidence.objects.for_tenant(workspace_id).filter(
        claim_id__in=claim_uuids,
    )
    if stance_filter:
        evidence_qs = evidence_qs.filter(stance__in=stance_filter)

    evidence_items: list[dict[str, Any]] = []
    for ev in evidence_qs:
        evidence_items.append(EvidenceSerializer(ev).data)

    grouped: dict[str, list] = {
        "supports": [],
        "contradicts": [],
        "qualifies": [],
        "supersedes": [],
    }
    for item in evidence_items:
        stance = item.get("stance", "supports")
        if stance in grouped:
            grouped[stance].append(item)

    log_read_audit(
        principal=principal,
        tool_name="claim_evidence_get",
        workspace_id=str(workspace_id),
        request_id=_get_request_id(request),
    )

    return Response(
        make_envelope(
            request_id=_get_request_id(request),
            workspace_id=f"ws_{workspace_id.hex}",
            workspace_revision=0,
            data={
                "evidence": evidence_items,
                "grouped": grouped,
            },
        )
    )


@api_view(["GET"])
@permission_classes([AllowAny])
def source_ingest_status_view(request: Any, source_version_id: str) -> Response:
    """Read extraction/indexing progress and warnings.

    Per architecture section 6.1: source_ingest_status_get, Risk tier R0.
    """
    try:
        principal = require_principal(request)
    except AuthenticationRequiredError:
        return _error_response(
            "AUTHENTICATION_REQUIRED",
            "Authentication required",
            http_status=401,
        )

    workspace_id_str = request.GET.get("workspace_id")
    ws_result = _check_workspace_access(request, workspace_id_str)
    if isinstance(ws_result, Response):
        return ws_result
    workspace_id = ws_result

    try:
        sv_uuid = uuid.UUID(source_version_id.replace("sv_", ""))
    except ValueError:
        return _error_response(
            "VALIDATION_ERROR",
            "Invalid source_version_id format",
            _get_request_id(request),
            http_status=404,
        )

    try:
        sv = SourceVersion.objects.for_tenant(workspace_id).get(id_uuid=sv_uuid)
    except SourceVersion.DoesNotExist:
        return _error_response(
            "NOT_FOUND",
            "Source version not found",
            _get_request_id(request),
            http_status=404,
        )

    chunk_count = sv.chunks.count()

    log_read_audit(
        principal=principal,
        tool_name="source_ingest_status_get",
        workspace_id=str(workspace_id),
        object_ref=source_version_id,
        request_id=_get_request_id(request),
    )

    return Response(
        make_envelope(
            request_id=_get_request_id(request),
            workspace_id=f"ws_{workspace_id.hex}",
            workspace_revision=0,
            data={
                "source_version_id": sv.id_str,
                "extractor_version": sv.extractor_version,
                "extraction_warnings": sv.extraction_warnings,
                "chunk_count": chunk_count,
                "mime_type": sv.mime_type,
                "object_size": sv.object_size,
                "status": "completed" if chunk_count > 0 else "pending",
            },
        )
    )


@api_view(["GET"])
@permission_classes([AllowAny])
def workflow_status_view(request: Any, run_id: str) -> Response:
    """Read state, progress, pending input/approval, cost, and partial artifacts.

    Per architecture section 6.1: workflow_status_get, Risk tier R0.
    """
    try:
        principal = require_principal(request)
    except AuthenticationRequiredError:
        return _error_response(
            "AUTHENTICATION_REQUIRED",
            "Authentication required",
            http_status=401,
        )

    workspace_id_str = request.GET.get("workspace_id")
    ws_result = _check_workspace_access(request, workspace_id_str)
    if isinstance(ws_result, Response):
        return ws_result
    workspace_id = ws_result

    try:
        run_uuid = uuid.UUID(run_id.replace("run_", ""))
    except ValueError:
        return _error_response(
            "VALIDATION_ERROR",
            "Invalid run_id format",
            _get_request_id(request),
            http_status=404,
        )

    try:
        run = WorkflowRun.objects.for_tenant(workspace_id).get(id_uuid=run_uuid)
    except WorkflowRun.DoesNotExist:
        return _error_response(
            "NOT_FOUND",
            "Workflow run not found",
            _get_request_id(request),
            http_status=404,
        )

    run_data = WorkflowRunSerializer(run).data

    log_read_audit(
        principal=principal,
        tool_name="workflow_status_get",
        workspace_id=str(workspace_id),
        object_ref=run_id,
        request_id=_get_request_id(request),
    )

    return Response(
        make_envelope(
            request_id=_get_request_id(request),
            workspace_id=f"ws_{workspace_id.hex}",
            workspace_revision=0,
            data={"workflow": run_data},
        )
    )
