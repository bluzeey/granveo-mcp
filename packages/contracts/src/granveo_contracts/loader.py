"""Schema loader for Python - reads JSON Schema files and provides Pydantic model generation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from granveo_contracts._schema_manifest import SCHEMA_MANIFEST

SCHEMAS_DIR = Path(__file__).parent.parent.parent / "schemas"

CONTRACTS_VERSION = "0.1.0"

PROTOCOL_VERSIONS = {
    "MODERN": "2026-07-28",
    "LEGACY": "2025-11-25",
}

ID_PREFIXES = {
    "workspace": "ws_",
    "source": "src_",
    "source_version": "sv_",
    "chunk": "chk_",
    "entity": "ent_",
    "claim": "cl_",
    "evidence": "ev_",
    "relation": "rel_",
    "synthesis": "syn_",
    "workflow_run": "run_",
    "step_run": "step_",
    "approval": "apv_",
    "audit_event": "aud_",
    "request": "req_",
    "preview": "preview_",
}


def load_all_schemas() -> dict[str, dict[str, Any]]:
    """Load all JSON Schema files into a dict keyed by $id."""
    schemas: dict[str, dict[str, Any]] = {}
    for entry in SCHEMA_MANIFEST:
        schema_path = SCHEMAS_DIR / entry["file"]
        if schema_path.exists():
            schema = json.loads(schema_path.read_text())
            if "$id" in schema:
                schemas[schema["$id"]] = schema
    return schemas


def load_schema_by_id(schema_id: str) -> dict[str, Any] | None:
    """Load a single schema by its $id."""
    return load_all_schemas().get(schema_id)


def load_schemas_by_category(category: str) -> list[dict[str, Any]]:
    """Load all schemas in a category (entities, tools, envelopes, workflows)."""
    category_dir = SCHEMAS_DIR / category
    if not category_dir.exists():
        return []
    return [json.loads(f.read_text()) for f in sorted(category_dir.rglob("*.json"))]


__all__ = [
    "CONTRACTS_VERSION",
    "PROTOCOL_VERSIONS",
    "ID_PREFIXES",
    "SCHEMA_MANIFEST",
    "load_all_schemas",
    "load_schema_by_id",
    "load_schemas_by_category",
]
