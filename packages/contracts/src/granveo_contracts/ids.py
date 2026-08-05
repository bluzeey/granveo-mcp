"""Identifier generation utilities for Granveo entities."""

from __future__ import annotations

import secrets
import time

from granveo_contracts.loader import ID_PREFIXES


def generate_idv7_prefix() -> str:
    """Generate a time-sortable prefix (UUIDv7-style: 48-bit timestamp + random)."""
    ts_ms = int(time.time() * 1000)
    ts_hex = f"{ts_ms:012x}"
    rand_hex = secrets.token_hex(6)
    return ts_hex + rand_hex


def generate_id(entity_type: str) -> str:
    """Generate an opaque, sortable identifier for the given entity type."""
    prefix = ID_PREFIXES.get(entity_type)
    if prefix is None:
        raise ValueError(f"Unknown entity type: {entity_type}")
    return f"{prefix}{generate_idv7_prefix()}"


def generate_request_id() -> str:
    """Generate a request ID."""
    return generate_id("request")


__all__ = ["generate_id", "generate_request_id", "generate_idv7_prefix"]
