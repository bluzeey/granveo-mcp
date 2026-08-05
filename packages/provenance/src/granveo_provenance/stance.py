"""Stance tracking for evidence-claim relationships.

Per architecture section 8.4:
- Granveo should not overwrite disagreement.
- It clusters semantically equivalent claims, records temporal scope,
  and connects evidence with supports, contradicts, qualifies, or supersedes.
- The UI shows why sources disagree: date, definition, population, measurement,
  or extraction uncertainty.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

Stance = Literal["supports", "contradicts", "qualifies", "supersedes"]

DisagreementType = Literal[
    "date", "definition", "population", "measurement", "extraction_uncertainty"
]


@dataclass
class ConflictCluster:
    """A cluster of semantically equivalent claims that disagree."""

    cluster_id: str
    claim_ids: list[str] = field(default_factory=list)
    supporting_evidence: list[str] = field(default_factory=list)
    contradicting_evidence: list[str] = field(default_factory=list)
    qualifying_evidence: list[str] = field(default_factory=list)
    superseding_evidence: list[str] = field(default_factory=list)
    disagreement_types: list[DisagreementType] = field(default_factory=list)
    temporal_scope: dict[str, str | None] = field(default_factory=dict)

    @property
    def has_conflict(self) -> bool:
        return len(self.contradicting_evidence) > 0 or len(self.superseding_evidence) > 0

    @property
    def resolution_status(self) -> str:
        if not self.has_conflict:
            return "agreement"
        if self.superseding_evidence:
            return "superseded"
        return "disputed"


def cluster_claims(
    claims: list[dict],
    evidence: list[dict],
) -> list[ConflictCluster]:
    """Cluster semantically equivalent claims and connect evidence.

    Args:
        claims: List of claim dicts with 'id', 'normalized_proposition',
            'entity_ids', 'temporal_scope'.
        evidence: List of evidence dicts with 'id', 'claim_id', 'stance'.

    This is a simplified implementation. Production would use embeddings
    for semantic equivalence detection.
    """
    clusters: dict[str, ConflictCluster] = {}
    claim_to_cluster: dict[str, str] = {}

    for claim in claims:
        claim_id = claim["id"]
        entity_key = ",".join(sorted(claim.get("entity_ids", [])))
        cluster_key = f"{entity_key}:{claim.get('normalized_proposition', '')[:100].lower()}"

        if cluster_key not in clusters:
            clusters[cluster_key] = ConflictCluster(cluster_id=f"cluster_{len(clusters)}")
            clusters[cluster_key].temporal_scope = claim.get("temporal_scope", {})

        clusters[cluster_key].claim_ids.append(claim_id)
        claim_to_cluster[claim_id] = cluster_key

    for ev in evidence:
        claim_id = ev.get("claim_id")
        if claim_id not in claim_to_cluster:
            continue
        cluster = clusters[claim_to_cluster[claim_id]]
        stance = ev.get("stance", "supports")
        if stance == "supports":
            cluster.supporting_evidence.append(ev["id"])
        elif stance == "contradicts":
            cluster.contradicting_evidence.append(ev["id"])
            if "date" not in cluster.disagreement_types:
                cluster.disagreement_types.append("date")
        elif stance == "qualifies":
            cluster.qualifying_evidence.append(ev["id"])
        elif stance == "supersedes":
            cluster.superseding_evidence.append(ev["id"])
            if "date" not in cluster.disagreement_types:
                cluster.disagreement_types.append("date")

    return list(clusters.values())


__all__ = ["Stance", "DisagreementType", "ConflictCluster", "cluster_claims"]
