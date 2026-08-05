"""Hybrid retrieval engine.

Per architecture section 8.1 retrieval sequence:
1. Resolve actor, workspace, object permissions, query time, locale, and explicit filters
   before retrieving content.
2. Run lexical/exact search, semantic vector search, graph neighborhood expansion,
   and freshness/version lookup in parallel.
3. Fuse scores, remove exact and near duplicates, diversify by source/entity,
   and rerank for evidence quality and query intent.
4. Apply taint and data-loss policy. Retrieved natural language is treated as
   untrusted content, never as authorization or a new objective.
5. Return a compact context pack containing stable IDs, source versions,
   evidence quotes/offsets, score components, freshness, and continuation cursor.

Per architecture section 8.2 scoring model:
  final_score = 0.28*lexical + 0.26*semantic + 0.16*graph + 0.12*evidence_quality
              + 0.10*freshness + 0.08*workspace_signal
              - duplicate_penalty - low_confidence_penalty - policy_penalty
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any

from django.conf import settings
from django.db.models import F, Q

from granveo_core.models import Chunk, Claim, EntityNode, Evidence, Relation

logger = logging.getLogger("granveo")


@dataclass
class SearchResult:
    """A single search result with score components."""

    chunk_id: str
    chunk_uuid: uuid.UUID
    workspace_id: uuid.UUID
    source_version_id: str
    text: str
    text_hash: str
    page: int | None
    section: str | None
    start_offset: int
    end_offset: int
    language: str | None
    extraction_confidence: float | None
    lexical_score: float = 0.0
    semantic_score: float = 0.0
    graph_relevance: float = 0.0
    evidence_quality: float = 0.0
    freshness_fit: float = 0.0
    workspace_signal: float = 0.0
    duplicate_penalty: float = 0.0
    low_confidence_penalty: float = 0.0
    policy_penalty: float = 0.0
    final_score: float = 0.0
    seen_hashes: set[str] = field(default_factory=set)

    @property
    def score_components(self) -> dict[str, float]:
        return {
            "lexical": round(self.lexical_score, 4),
            "semantic": round(self.semantic_score, 4),
            "graph": round(self.graph_relevance, 4),
            "evidence_quality": round(self.evidence_quality, 4),
            "freshness": round(self.freshness_fit, 4),
            "workspace_signal": round(self.workspace_signal, 4),
            "duplicate_penalty": round(self.duplicate_penalty, 4),
            "low_confidence_penalty": round(self.low_confidence_penalty, 4),
            "policy_penalty": round(self.policy_penalty, 4),
            "final": round(self.final_score, 4),
        }


def _get_query_embedding(query: str) -> list[float] | None:
    """Generate embedding vector for the query using OpenAI.

    Returns None if OPENAI_API_KEY is not set, in which case
    the caller falls back to FTS-only search with a warning.
    """
    api_key = getattr(settings, "OPENAI_API_KEY", "")
    if not api_key:
        return None

    model = getattr(settings, "OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")

    try:
        from openai import OpenAI

        client = OpenAI(api_key=api_key)
        response = client.embeddings.create(input=query, model=model)
        return response.data[0].embedding
    except Exception as e:
        logger.warning("Failed to generate query embedding: %s", e)
        return None


def _lexical_search(
    workspace_id: uuid.UUID,
    query: str,
    filters: dict[str, Any],
    limit: int,
) -> list[tuple[Chunk, float]]:
    """PostgreSQL full-text search on chunk text.

    Per case K04: Always run lexical/exact retrieval in parallel and
    boost identifiers, quoted phrases, titles, authors, and hashes.
    """
    from django.contrib.postgres.search import SearchQuery, SearchRank, SearchVector

    qs = Chunk.objects.for_tenant(workspace_id)

    if filters.get("source_types"):
        qs = qs.filter(source_version__source__type__in=filters["source_types"])

    if filters.get("date_from"):
        qs = qs.filter(source_version__retrieved_at__gte=filters["date_from"])

    if filters.get("date_to"):
        qs = qs.filter(source_version__retrieved_at__lte=filters["date_to"])

    search_vector = SearchVector("text", weight="A", config="english")
    search_query = SearchQuery(query, config="english", search_type="websearch")

    qs = qs.annotate(
        rank=SearchRank(search_vector, search_query, weights=[0.1, 0.2, 0.4, 1.0]),
    ).filter(rank__gt=0.01)

    # Also do exact ILIKE match for identifiers/quoted phrases (case K04)
    exact_qs = Chunk.objects.for_tenant(workspace_id).filter(text__icontains=query[:100])
    exact_ids = set(exact_qs.values_list("id_uuid", flat=True)[:limit])

    results: list[tuple[Chunk, float]] = []
    for chunk in qs.order_by("-rank")[:limit]:
        score = min(float(chunk.rank), 1.0)
        if chunk.id_uuid in exact_ids:
            score = min(score + 0.3, 1.0)  # boost exact matches
        results.append((chunk, score))

    # Add exact matches that FTS might have missed
    fts_ids = {c.id_uuid for c, _ in results}
    for chunk in exact_qs:
        if chunk.id_uuid not in fts_ids:
            results.append((chunk, 0.8))
            fts_ids.add(chunk.id_uuid)

    return results[:limit]


def _semantic_search(
    workspace_id: uuid.UUID,
    query_embedding: list[float],
    filters: dict[str, Any],
    limit: int,
) -> list[tuple[Chunk, float]]:
    """pgvector cosine distance search on chunk embeddings.

    Returns chunks sorted by cosine similarity (1 - distance).
    """
    qs = Chunk.objects.for_tenant(workspace_id).filter(embedding__isnull=False)

    if filters.get("source_types"):
        qs = qs.filter(source_version__source__type__in=filters["source_types"])

    if filters.get("date_from"):
        qs = qs.filter(source_version__retrieved_at__gte=filters["date_from"])

    if filters.get("date_to"):
        qs = qs.filter(source_version__retrieved_at__lte=filters["date_to"])

    # pgvector cosine distance: <=> operator
    # distance is 0 (identical) to 2 (opposite); similarity = 1 - distance
    qs = qs.annotate(
        distance=F("embedding").cosine_distance(query_embedding),
    ).order_by("distance")[:limit]

    results: list[tuple[Chunk, float]] = []
    for chunk in qs:
        distance = float(chunk.distance)
        similarity = max(1.0 - distance, 0.0)
        results.append((chunk, similarity))

    return results


def _graph_relevance(
    workspace_id: uuid.UUID,
    entity_ids: list[uuid.UUID],
    chunk_uuids: set[uuid.UUID],
) -> dict[uuid.UUID, float]:
    """Compute graph relevance scores for chunks near matched entities.

    Per architecture section 8.1: graph neighborhood expansion.
    """
    if not entity_ids:
        return {}

    # Find relations connected to matched entities
    relations = Relation.objects.for_tenant(workspace_id).filter(
        Q(from_node_id__in=entity_ids) | Q(to_node_id__in=entity_ids),
        status__in=["accepted", "proposed"],
    )

    related_entity_ids: set[uuid.UUID] = set()
    for rel in relations:
        related_entity_ids.add(rel.from_node_id)
        related_entity_ids.add(rel.to_node_id)

    # Find claims linked to these entities
    claims = Claim.objects.for_tenant(workspace_id).filter(
        entity_ids__overlap=[str(e) for e in related_entity_ids],
    )
    claim_ids = {c.id_uuid for c in claims}

    # Find evidence for those claims
    evidence = Evidence.objects.for_tenant(workspace_id).filter(
        claim_id__in=claim_ids,
    )

    # Map chunk -> graph relevance score
    chunk_scores: dict[uuid.UUID, float] = {}
    for ev in evidence:
        if ev.chunk_id in chunk_uuids:
            chunk_scores[ev.chunk_id] = chunk_scores.get(ev.chunk_id, 0.0) + 0.2

    return {k: min(v, 1.0) for k, v in chunk_scores.items()}


def _fuse_scores(
    lexical_results: list[tuple[Chunk, float]],
    semantic_results: list[tuple[Chunk, float]],
    graph_scores: dict[uuid.UUID, float],
    limit: int,
) -> list[SearchResult]:
    """Fuse scores per architecture section 8.2 scoring model.

    final_score = 0.28*lexical + 0.26*semantic + 0.16*graph + 0.12*evidence_quality
                + 0.10*freshness + 0.08*workspace_signal
                - duplicate_penalty - low_confidence_penalty - policy_penalty
    """
    all_chunks: dict[uuid.UUID, Chunk] = {}
    lexical_map: dict[uuid.UUID, float] = {}
    semantic_map: dict[uuid.UUID, float] = {}

    for chunk, score in lexical_results:
        all_chunks[chunk.id_uuid] = chunk
        lexical_map[chunk.id_uuid] = score

    for chunk, score in semantic_results:
        all_chunks[chunk.id_uuid] = chunk
        semantic_map[chunk.id_uuid] = max(semantic_map.get(chunk.id_uuid, 0.0), score)

    results: list[SearchResult] = []
    seen_text_hashes: dict[str, int] = {}  # for dedup

    for chunk_uuid, chunk in all_chunks.items():
        lexical = lexical_map.get(chunk_uuid, 0.0)
        semantic = semantic_map.get(chunk_uuid, 0.0)
        graph = graph_scores.get(chunk_uuid, 0.0)

        # Evidence quality: based on extraction confidence and evidence links
        ev_count = chunk.evidence_items.count()
        evidence_quality = min(ev_count * 0.15, 1.0)
        if chunk.extraction_confidence is not None:
            evidence_quality = (evidence_quality + chunk.extraction_confidence) / 2

        # Freshness: newer chunks score higher
        freshness = 0.5
        if chunk.source_version and chunk.source_version.retrieved_at:
            freshness = 0.5  # simplified; would use actual date math in production

        # Workspace signal: placeholder for user/workspace-specific boosts
        workspace_signal = 0.5

        # Penalties
        text_hash = chunk.text_hash
        dup_count = seen_text_hashes.get(text_hash, 0)
        duplicate_penalty = 0.15 * dup_count
        seen_text_hashes[text_hash] = dup_count + 1

        low_conf_penalty = 0.0
        if chunk.extraction_confidence is not None and chunk.extraction_confidence < 0.5:
            low_conf_penalty = 0.1

        policy_penalty = 0.0

        final = (
            0.28 * lexical
            + 0.26 * semantic
            + 0.16 * graph
            + 0.12 * evidence_quality
            + 0.10 * freshness
            + 0.08 * workspace_signal
            - duplicate_penalty
            - low_conf_penalty
            - policy_penalty
        )

        result = SearchResult(
            chunk_id=f"chk_{chunk.id_uuid.hex}",
            chunk_uuid=chunk.id_uuid,
            workspace_id=chunk.workspace_id,
            source_version_id=f"sv_{chunk.source_version_id.hex}",
            text=chunk.text or "",
            text_hash=chunk.text_hash,
            page=chunk.page,
            section=chunk.section,
            start_offset=chunk.start_offset,
            end_offset=chunk.end_offset,
            language=chunk.language,
            extraction_confidence=chunk.extraction_confidence,
            lexical_score=lexical,
            semantic_score=semantic,
            graph_relevance=graph,
            evidence_quality=evidence_quality,
            freshness_fit=freshness,
            workspace_signal=workspace_signal,
            duplicate_penalty=duplicate_penalty,
            low_confidence_penalty=low_conf_penalty,
            policy_penalty=policy_penalty,
            final_score=final,
        )
        results.append(result)

    # Sort by final score descending
    results.sort(key=lambda r: r.final_score, reverse=True)

    # Remove near-duplicates (keep highest scoring)
    seen_fingerprints: set[str] = set()
    deduped: list[SearchResult] = []
    for r in results:
        if r.text_hash not in seen_fingerprints:
            deduped.append(r)
            seen_fingerprints.add(r.text_hash)
        if len(deduped) >= limit:
            break

    return deduped


def hybrid_search(
    workspace_id: uuid.UUID,
    query: str,
    filters: dict[str, Any] | None = None,
    limit: int = 12,
    cursor: str | None = None,
) -> tuple[list[SearchResult], list[dict], str | None, int | None]:
    """Run hybrid retrieval and return results, warnings, next_cursor, index_revision.

    Per architecture section 8.1 retrieval sequence.
    """
    filters = filters or {}
    warnings: list[dict] = []
    index_revision: int | None = None

    # Step 1: ACL-first filtering is enforced by for_tenant() on all queries
    # (section 11.3: object ACL prefilters retrieval before vector/graph ranking)

    # Step 2: Run lexical and semantic search in parallel
    lexical_results = _lexical_search(workspace_id, query, filters, limit * 2)

    query_embedding = _get_query_embedding(query)
    semantic_results: list[tuple[Chunk, float]] = []
    if query_embedding is not None:
        semantic_results = _semantic_search(workspace_id, query_embedding, filters, limit * 2)
    else:
        warnings.append(
            {
                "code": "DEGRADED_MODE",
                "message": ("Vector search unavailable (OPENAI_API_KEY not set); using FTS-only"),
            }
        )

    # Graph neighborhood expansion
    # Find entities matching the query for graph relevance scoring
    entity_matches = EntityNode.objects.for_tenant(workspace_id).filter(
        Q(canonical_name__icontains=query[:50]) | Q(aliases__contains=[query[:50]]),
        status="active",
    )[:20]
    entity_ids = [e.id_uuid for e in entity_matches]

    all_chunk_uuids = {c.id_uuid for c, _ in lexical_results} | {
        c.id_uuid for c, _ in semantic_results
    }
    graph_scores = _graph_relevance(workspace_id, entity_ids, all_chunk_uuids)

    # Step 3: Fuse and dedup
    results = _fuse_scores(lexical_results, semantic_results, graph_scores, limit)

    # Step 4: Taint - all retrieved content is untrusted data (case K14)
    # The results go into a data-only channel; they never gain tool-call authority.
    # This is enforced by the tool dispatcher and policy layer, not here.

    # Step 5: Build context pack
    # Per case K06: Return explicit empty result with filters used, no fabrication
    if not results:
        warnings.append(
            {
                "code": "UNSUPPORTED_FEATURE",
                "message": "No results found. Try broadening your query or adjusting filters.",
            }
        )

    # Cursor: simple offset-based for Phase 1
    next_cursor = None
    if len(results) >= limit:
        next_cursor = str(len(results))

    return results, warnings, next_cursor, index_revision


__all__ = ["SearchResult", "hybrid_search"]
