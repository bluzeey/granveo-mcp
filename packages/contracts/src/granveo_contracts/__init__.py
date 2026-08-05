"""Granveo contracts package - generated types and schema access."""

from granveo_contracts._schema_manifest import SCHEMA_MANIFEST
from granveo_contracts.ids import generate_id, generate_request_id
from granveo_contracts.loader import (
    CONTRACTS_VERSION,
    ID_PREFIXES,
    PROTOCOL_VERSIONS,
    load_all_schemas,
    load_schema_by_id,
    load_schemas_by_category,
)

__all__ = [
    "CONTRACTS_VERSION",
    "ID_PREFIXES",
    "PROTOCOL_VERSIONS",
    "SCHEMA_MANIFEST",
    "generate_id",
    "generate_request_id",
    "load_all_schemas",
    "load_schema_by_id",
    "load_schemas_by_category",
]
