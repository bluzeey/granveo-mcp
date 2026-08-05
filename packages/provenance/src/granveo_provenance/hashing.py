"""Hashing utilities for content provenance.

Per architecture section 7.2:
- Source content uses SHA-256 plus normalized-text fingerprints.
- Exact hash is authoritative; similarity only proposes a merge.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata


def sha256_hash(data: bytes) -> str:
    """Compute SHA-256 hash of bytes and return as 'sha256:...' string."""
    return f"sha256:{hashlib.sha256(data).hexdigest()}"


def sha256_hash_text(text: str) -> str:
    """Compute SHA-256 hash of a UTF-8 string."""
    return sha256_hash(text.encode("utf-8"))


def normalize_text(text: str) -> str:
    """Normalize text for similarity comparison.

    - NFKD normalization to decompose combined characters
    - Lowercase
    - Collapse whitespace
    - Strip common punctuation
    """
    normalized = unicodedata.normalize("NFKD", text)
    normalized = normalized.lower()
    normalized = re.sub(r"\s+", " ", normalized)
    normalized = re.sub(r"[^\w\s]", "", normalized)
    return normalized.strip()


def text_fingerprint(text: str) -> str:
    """Compute a normalized-text fingerprint hash.

    This is used for similarity/dedup. Two texts with the same fingerprint
    are near-duplicates. Similarity only proposes a merge; exact hash is authoritative.
    """
    normalized = normalize_text(text)
    return sha256_hash_text(normalized)


def compute_quote_hash(quote: str) -> str:
    """Compute hash of an exact quotation for citation binding."""
    return sha256_hash_text(quote.strip())


def compute_diff_hash(diff_payload: bytes | str) -> str:
    """Compute hash of a graph patch diff for approval binding."""
    if isinstance(diff_payload, str):
        diff_payload = diff_payload.encode("utf-8")
    return sha256_hash(diff_payload)


__all__ = [
    "sha256_hash",
    "sha256_hash_text",
    "normalize_text",
    "text_fingerprint",
    "compute_quote_hash",
    "compute_diff_hash",
]
