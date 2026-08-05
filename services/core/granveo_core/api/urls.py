"""API URL routes for read-only MCP tools.

Per architecture section 5.1 and 6.1.
"""

from django.urls import path

from granveo_core.api.views import (
    claim_evidence_view,
    graph_neighborhood_view,
    knowledge_search_view,
    node_get_view,
    source_ingest_status_view,
    source_read_view,
    workflow_status_view,
    workspace_list_view,
)

urlpatterns = [
    path("workspaces", workspace_list_view, name="workspace_list"),
    path("knowledge/search", knowledge_search_view, name="knowledge_search"),
    path("nodes/<str:node_id>", node_get_view, name="node_get"),
    path("graph/neighborhood", graph_neighborhood_view, name="graph_neighborhood"),
    path("sources/<str:source_version_id>/read", source_read_view, name="source_read"),
    path("claims/evidence", claim_evidence_view, name="claim_evidence"),
    path(
        "sources/<str:source_version_id>/ingest-status",
        source_ingest_status_view,
        name="source_ingest_status",
    ),
    path("workflows/<str:run_id>/status", workflow_status_view, name="workflow_status"),
]
