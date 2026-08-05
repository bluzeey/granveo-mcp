"""Granveo provenance package - source/claim/evidence helpers."""

from granveo_provenance.citation import (
    BrokenCitation,
    Citation,
    build_citation,
    verify_citation,
)
from granveo_provenance.entity_resolution import (
    EntityMatchCandidate,
    MergeProposal,
    find_alias_matches,
    find_exact_hash_matches,
    find_text_similarity_matches,
    find_url_matches,
    normalize_url,
    propose_merge,
)
from granveo_provenance.hashing import (
    compute_diff_hash,
    compute_quote_hash,
    normalize_text,
    sha256_hash,
    sha256_hash_text,
    text_fingerprint,
)
from granveo_provenance.stance import (
    ConflictCluster,
    DisagreementType,
    Stance,
    cluster_claims,
)

__all__ = [
    # Hashing
    "sha256_hash",
    "sha256_hash_text",
    "normalize_text",
    "text_fingerprint",
    "compute_quote_hash",
    "compute_diff_hash",
    # Citation
    "Citation",
    "BrokenCitation",
    "build_citation",
    "verify_citation",
    # Entity resolution
    "EntityMatchCandidate",
    "MergeProposal",
    "normalize_url",
    "find_exact_hash_matches",
    "find_alias_matches",
    "find_url_matches",
    "find_text_similarity_matches",
    "propose_merge",
    # Stance tracking
    "Stance",
    "DisagreementType",
    "ConflictCluster",
    "cluster_claims",
]
