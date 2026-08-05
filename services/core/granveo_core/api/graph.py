"""Graph neighborhood BFS and source read chunk assembly.

Per architecture section 6.1:
- graph_neighborhood_get: Return a bounded, paginated subgraph around seed nodes.
- source_read: Read a source version, page/offset range, extraction warnings, and citations.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from django.db.models import Q

from granveo_core.models import Chunk, EntityNode, Relation, SourceVersion


@dataclass
class GraphNeighborhood:
    """Bounded subgraph around seed nodes."""

    nodes: list[dict[str, Any]]
    edges: list[dict[str, Any]]
    truncated: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "nodes": self.nodes,
            "edges": self.edges,
            "truncated": self.truncated,
        }


def graph_neighborhood(
    workspace_id: uuid.UUID,
    seed_node_ids: list[uuid.UUID],
    max_depth: int = 1,
    max_nodes: int = 50,
    relation_types: list[str] | None = None,
    status_filter: list[str] | None = None,
) -> GraphNeighborhood:
    """BFS from seed nodes up to max_depth, capped at max_nodes.

    Per case K05: Apply degree caps, cluster summaries, and interactive expansion
    rather than returning the whole graph.
    """
    if status_filter is None:
        status_filter = ["accepted", "proposed"]

    collected_nodes: dict[uuid.UUID, EntityNode] = {}
    collected_edges: dict[uuid.UUID, Relation] = {}

    # Start with seed nodes
    seeds = EntityNode.objects.for_tenant(workspace_id).filter(
        id_uuid__in=seed_node_ids,
    )
    for seed in seeds:
        collected_nodes[seed.id_uuid] = seed

    current_frontier = set(collected_nodes.keys())

    for _depth in range(max_depth):
        if not current_frontier or len(collected_nodes) >= max_nodes:
            break

        # Find relations from/to current frontier
        rel_qs = Relation.objects.for_tenant(workspace_id).filter(
            Q(from_node_id__in=current_frontier) | Q(to_node_id__in=current_frontier),
            status__in=status_filter,
        )

        if relation_types:
            rel_qs = rel_qs.filter(type__in=relation_types)

        new_frontier: set[uuid.UUID] = set()
        for rel in rel_qs:
            if rel.id_uuid not in collected_edges:
                collected_edges[rel.id_uuid] = rel
            other = rel.to_node_id if rel.from_node_id in current_frontier else rel.from_node_id
            if other not in collected_nodes:
                new_frontier.add(other)

        # Fetch new nodes
        if new_frontier:
            new_nodes = EntityNode.objects.for_tenant(workspace_id).filter(
                id_uuid__in=new_frontier,
                status__in=["active", "proposed"],
            )
            for node in new_nodes:
                if len(collected_nodes) >= max_nodes:
                    break
                collected_nodes[node.id_uuid] = node

        current_frontier = new_frontier

    truncated = len(collected_nodes) >= max_nodes

    # Serialize nodes
    nodes_list: list[dict[str, Any]] = []
    for node in collected_nodes.values():
        nodes_list.append(
            {
                "id": node.id_str,
                "workspace_id": f"ws_{node.workspace_id.hex}",
                "canonical_name": node.canonical_name,
                "type": node.type,
                "status": node.status,
                "revision": node.revision,
            }
        )

    # Serialize edges
    edges_list: list[dict[str, Any]] = []
    for edge in collected_edges.values():
        edges_list.append(
            {
                "id": edge.id_str,
                "workspace_id": f"ws_{edge.workspace_id.hex}",
                "from_node_id": f"ent_{edge.from_node_id.hex}",
                "to_node_id": f"ent_{edge.to_node_id.hex}",
                "type": edge.type,
                "status": edge.status,
                "confidence": edge.confidence,
            }
        )

    return GraphNeighborhood(
        nodes=nodes_list,
        edges=edges_list,
        truncated=truncated,
    )


def get_node_with_neighborhood_counts(
    workspace_id: uuid.UUID,
    node_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Fetch a single node with concise neighborhood counts.

    Per architecture section 6.1: node_get returns one node, version,
    permissions, and concise neighborhood counts.
    """
    try:
        node = EntityNode.objects.for_tenant(workspace_id).get(id_uuid=node_id)
    except EntityNode.DoesNotExist:
        return None

    outgoing = (
        Relation.objects.for_tenant(workspace_id)
        .filter(
            from_node_id=node_id,
            status="accepted",
        )
        .count()
    )
    incoming = (
        Relation.objects.for_tenant(workspace_id)
        .filter(
            to_node_id=node_id,
            status="accepted",
        )
        .count()
    )

    return {
        "id": node.id_str,
        "workspace_id": f"ws_{node.workspace_id.hex}",
        "canonical_name": node.canonical_name,
        "type": node.type,
        "aliases": node.aliases,
        "external_ids": node.external_ids,
        "description": node.description,
        "status": node.status,
        "redirect_to": f"ent_{node.redirect_to_id.hex}" if node.redirect_to_id else None,
        "revision": node.revision,
        "neighborhood_counts": {
            "outgoing_accepted": outgoing,
            "incoming_accepted": incoming,
        },
    }


def read_source_version(
    workspace_id: uuid.UUID,
    source_version_id: uuid.UUID,
    page: int | None = None,
    start_offset: int | None = None,
    end_offset: int | None = None,
    max_chars: int = 10000,
) -> dict[str, Any] | None:
    """Read a source version with page/offset range.

    Assembles text from Chunk rows ordered by start_offset.
    Returns text with page/offset metadata and extraction warnings.
    """
    try:
        sv = SourceVersion.objects.for_tenant(workspace_id).get(id_uuid=source_version_id)
    except SourceVersion.DoesNotExist:
        return None

    chunks_qs = (
        Chunk.objects.for_tenant(workspace_id)
        .filter(
            source_version_id=source_version_id,
        )
        .order_by("start_offset")
    )

    if page is not None:
        chunks_qs = chunks_qs.filter(page=page)

    if start_offset is not None:
        chunks_qs = chunks_qs.filter(start_offset__gte=start_offset)

    if end_offset is not None:
        chunks_qs = chunks_qs.filter(end_offset__lte=end_offset)

    chunks = list(chunks_qs)

    # Assemble text, respecting max_chars
    assembled_text = ""
    chunk_summaries: list[dict[str, Any]] = []
    total_chars = 0

    for chunk in chunks:
        chunk_text = chunk.text or ""
        remaining = max_chars - total_chars
        if remaining <= 0:
            break
        if len(chunk_text) > remaining:
            chunk_text = chunk_text[:remaining]

        assembled_text += chunk_text
        total_chars += len(chunk_text)

        chunk_summaries.append(
            {
                "id": chunk.id_str,
                "page": chunk.page,
                "section": chunk.section,
                "start_offset": chunk.start_offset,
                "end_offset": chunk.end_offset,
                "text_hash": chunk.text_hash,
                "language": chunk.language,
                "extraction_confidence": chunk.extraction_confidence,
                "text_length": len(chunk_text),
            }
        )

    return {
        "source_version_id": sv.id_str,
        "source_id": f"src_{sv.source_id.hex}",
        "workspace_id": f"ws_{sv.workspace_id.hex}",
        "content_hash": sv.content_hash,
        "mime_type": sv.mime_type,
        "extractor_version": sv.extractor_version,
        "extraction_warnings": sv.extraction_warnings,
        "retrieved_at": sv.retrieved_at.isoformat() if sv.retrieved_at else None,
        "text": assembled_text,
        "total_chars": total_chars,
        "truncated": total_chars >= max_chars,
        "chunks": chunk_summaries,
    }


__all__ = [
    "GraphNeighborhood",
    "graph_neighborhood",
    "get_node_with_neighborhood_counts",
    "read_source_version",
]
