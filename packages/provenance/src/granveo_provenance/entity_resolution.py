"""Entity resolution helpers.

Per architecture section 7.2 and 7.3:
- Layered dedup: hash, normalized URL, text similarity, and user-visible merge suggestions.
- Merges are reversible proposals and retain redirect lineage.
- Never merge solely by title.
- Preserve old IDs as redirects and avoid silently rewriting citations.
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlparse, urlunparse

from granveo_provenance.hashing import normalize_text, sha256_hash_text


@dataclass
class EntityMatchCandidate:
    """A candidate match for entity resolution."""

    entity_id: str
    canonical_name: str
    match_type: str  # "exact_hash", "normalized_url", "text_similarity", "alias"
    confidence: float  # 0.0 - 1.0
    needs_user_confirmation: bool = False


@dataclass
class MergeProposal:
    """A reversible merge proposal between two entities."""

    source_entity_id: str
    target_entity_id: str
    confidence: float
    reason: str
    provenance: str = "extraction"
    status: str = "proposed"


def normalize_url(url: str) -> str:
    """Normalize a URL for dedup comparison."""
    parsed = urlparse(url)
    scheme = parsed.scheme.lower() or "https"
    netloc = parsed.netloc.lower().rstrip(".")
    path = parsed.path.rstrip("/") or "/"
    query = parsed.query
    return urlunparse((scheme, netloc, path, "", query, ""))


def find_exact_hash_matches(
    new_name: str,
    existing: list[tuple[str, str, str]],
) -> list[EntityMatchCandidate]:
    """Find exact hash matches by canonical name.

    Args:
        new_name: The canonical name of the new entity.
        existing: List of (entity_id, canonical_name, text_fingerprint) tuples.
    """
    new_hash = sha256_hash_text(normalize_text(new_name))
    matches: list[EntityMatchCandidate] = []
    for entity_id, canonical_name, existing_fp in existing:
        if existing_fp == new_hash:
            matches.append(
                EntityMatchCandidate(
                    entity_id=entity_id,
                    canonical_name=canonical_name,
                    match_type="exact_hash",
                    confidence=1.0,
                    needs_user_confirmation=False,
                )
            )
    return matches


def find_alias_matches(
    new_name: str,
    existing: list[tuple[str, str, list[str]]],
) -> list[EntityMatchCandidate]:
    """Find matches based on aliases.

    Args:
        new_name: The canonical name or alias of the new entity.
        existing: List of (entity_id, canonical_name, aliases) tuples.
    """
    normalized_new = normalize_text(new_name)
    matches: list[EntityMatchCandidate] = []
    for entity_id, canonical_name, aliases in existing:
        for alias in aliases:
            if normalize_text(alias) == normalized_new:
                matches.append(
                    EntityMatchCandidate(
                        entity_id=entity_id,
                        canonical_name=canonical_name,
                        match_type="alias",
                        confidence=0.95,
                        needs_user_confirmation=False,
                    )
                )
                break
    return matches


def find_url_matches(
    new_url: str,
    existing: list[tuple[str, str, str]],
) -> list[EntityMatchCandidate]:
    """Find matches based on normalized URLs.

    Args:
        new_url: URL of the new entity.
        existing: List of (entity_id, canonical_name, url) tuples.
    """
    normalized_new = normalize_url(new_url)
    matches: list[EntityMatchCandidate] = []
    for entity_id, canonical_name, existing_url in existing:
        if normalize_url(existing_url) == normalized_new:
            matches.append(
                EntityMatchCandidate(
                    entity_id=entity_id,
                    canonical_name=canonical_name,
                    match_type="normalized_url",
                    confidence=0.9,
                    needs_user_confirmation=False,
                )
            )
    return matches


def find_text_similarity_matches(
    new_name: str,
    new_description: str | None,
    existing: list[tuple[str, str, str | None]],
    threshold: float = 0.85,
) -> list[EntityMatchCandidate]:
    """Find near-duplicate matches using text similarity.

    Uses simple Jaccard similarity on normalized token sets as a starting point.
    Production would use embeddings.

    Args:
        new_name: The canonical name of the new entity.
        new_description: Optional description text.
        existing: List of (entity_id, canonical_name, description) tuples.
        threshold: Minimum similarity score to consider a match.
    """
    new_text = normalize_text(f"{new_name} {new_description or ''}")
    new_tokens = set(new_text.split())
    matches: list[EntityMatchCandidate] = []

    for entity_id, canonical_name, description in existing:
        existing_text = normalize_text(f"{canonical_name} {description or ''}")
        existing_tokens = set(existing_text.split())
        if not new_tokens or not existing_tokens:
            continue
        intersection = new_tokens & existing_tokens
        union = new_tokens | existing_tokens
        jaccard = len(intersection) / len(union) if union else 0.0
        if jaccard >= threshold:
            matches.append(
                EntityMatchCandidate(
                    entity_id=entity_id,
                    canonical_name=canonical_name,
                    match_type="text_similarity",
                    confidence=jaccard,
                    needs_user_confirmation=True,
                )
            )
    return matches


def propose_merge(
    source_entity_id: str,
    target_entity_id: str,
    confidence: float,
    reason: str,
) -> MergeProposal:
    """Create a reversible merge proposal.

    Per architecture section 7.2: merges are reversible proposals and retain redirect lineage.
    """
    return MergeProposal(
        source_entity_id=source_entity_id,
        target_entity_id=target_entity_id,
        confidence=confidence,
        reason=reason,
        provenance="extraction",
        status="proposed",
    )


__all__ = [
    "EntityMatchCandidate",
    "MergeProposal",
    "normalize_url",
    "find_exact_hash_matches",
    "find_alias_matches",
    "find_url_matches",
    "find_text_similarity_matches",
    "propose_merge",
]
