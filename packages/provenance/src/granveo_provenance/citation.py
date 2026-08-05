"""Citation builder.

Per architecture section 8.3:
- Immutable target: source_version_id plus content hash, not only a live URL.
- Resolvable span: chunk_id, page/section, character or region offsets, and quotation hash.
- Visible provenance: source title, author/publisher where available, capture date,
  original URL, extraction warning.
- Claim linkage: every citation linked through Evidence to a specific Claim and stance.
- Broken-citation handling: mark invalid, exclude from verified publication, queue repair.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from granveo_provenance.hashing import compute_quote_hash

Stance = Literal["supports", "contradicts", "qualifies", "supersedes"]


@dataclass
class Citation:
    evidence_id: str
    source_version_id: str
    resource_uri: str
    claim_id: str | None = None
    page: int | None = None
    section: str | None = None
    start_offset: int | None = None
    end_offset: int | None = None
    quote_hash: str | None = None
    stance: Stance | None = None
    source_title: str | None = None
    source_author: str | None = None
    capture_date: str | None = None
    original_url: str | None = None
    extraction_warning: str | None = None

    def to_dict(self) -> dict:
        d: dict = {
            "evidence_id": self.evidence_id,
            "source_version_id": self.source_version_id,
            "resource_uri": self.resource_uri,
        }
        optional = [
            "claim_id",
            "page",
            "section",
            "start_offset",
            "end_offset",
            "quote_hash",
            "stance",
            "source_title",
            "source_author",
            "capture_date",
            "original_url",
            "extraction_warning",
        ]
        for key in optional:
            val = getattr(self, key)
            if val is not None:
                d[key] = val
        return d


def build_citation(
    evidence_id: str,
    source_version_id: str,
    workspace_id: str,
    *,
    claim_id: str | None = None,
    page: int | None = None,
    section: str | None = None,
    start_offset: int | None = None,
    end_offset: int | None = None,
    quote: str | None = None,
    stance: Stance | None = None,
    source_title: str | None = None,
    source_author: str | None = None,
    capture_date: str | None = None,
    original_url: str | None = None,
    extraction_warning: str | None = None,
) -> Citation:
    """Build a citation with immutable source version binding and resolvable span."""
    resource_uri = (
        f"https://app.granveo.com/w/{workspace_id}/sources/_/versions/{source_version_id}"
    )
    if page is not None:
        resource_uri += f"?page={page}"
    elif start_offset is not None:
        resource_uri += f"?offset={start_offset}"

    quote_hash = compute_quote_hash(quote) if quote else None

    return Citation(
        evidence_id=evidence_id,
        source_version_id=source_version_id,
        resource_uri=resource_uri,
        claim_id=claim_id,
        page=page,
        section=section,
        start_offset=start_offset,
        end_offset=end_offset,
        quote_hash=quote_hash,
        stance=stance,
        source_title=source_title,
        source_author=source_author,
        capture_date=capture_date,
        original_url=original_url,
        extraction_warning=extraction_warning,
    )


@dataclass
class BrokenCitation:
    evidence_id: str
    source_version_id: str
    chunk_id: str
    reason: str
    expected_hash: str
    actual_hash: str | None = None

    @property
    def is_broken(self) -> bool:
        return self.expected_hash != self.actual_hash


def verify_citation(
    evidence_id: str,
    source_version_id: str,
    chunk_id: str,
    expected_text_hash: str,
    actual_text_hash: str | None,
) -> BrokenCitation | None:
    """Verify a citation's chunk hash still matches the source version.

    Returns a BrokenCitation if the hash doesn't match, None if valid.
    Per architecture section 8.3 and case K08.
    """
    if expected_text_hash != actual_text_hash:
        return BrokenCitation(
            evidence_id=evidence_id,
            source_version_id=source_version_id,
            chunk_id=chunk_id,
            reason="Chunk hash mismatch after re-extraction or document version change",
            expected_hash=expected_text_hash,
            actual_hash=actual_text_hash,
        )
    return None


__all__ = ["Citation", "BrokenCitation", "build_citation", "verify_citation"]
