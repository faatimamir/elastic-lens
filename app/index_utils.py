"""Helpers for validating indices and inspecting Elasticsearch mappings."""

import re
from typing import Any

INDEX_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,254}$")
NUMERIC_TYPES = {"byte", "short", "integer", "long", "unsigned_long", "half_float", "float", "double", "scaled_float"}
DATE_TYPES = {"date", "date_nanos"}
EXACT_TYPES = {"keyword", "constant_keyword", "wildcard", "boolean", "byte", "short", "integer", "long", "unsigned_long", "half_float", "float", "double", "scaled_float", "date", "date_nanos", "ip", "version"}
TEXT_TYPES = {"text", "match_only_text", "search_as_you_type"}
FILTERABLE_TYPES = EXACT_TYPES | TEXT_TYPES | {"flattened"}


def validate_index(index: str) -> str:
    """Validate a single concrete index name and block hidden/system indices."""
    if not index or not INDEX_PATTERN.fullmatch(index) or index.startswith(("_", ".")):
        raise ValueError("Invalid index name or system indices are not accessible")
    return index


def flatten_properties(properties: dict[str, Any] | None, prefix: str = "", nested_path: str | None = None) -> list[dict[str, Any]]:
    """Flatten object mappings while retaining nested context and field capabilities."""
    fields: list[dict[str, Any]] = []
    for name, details in (properties or {}).items():
        path = f"{prefix}.{name}" if prefix else name
        field_type = details.get("type", "object")
        current_nested = path if field_type == "nested" else nested_path

        if "properties" in details:
            fields.extend(flatten_properties(details["properties"], path, current_nested))
            continue

        exact_field = path
        for subfield, subdetails in details.get("fields", {}).items():
            if subdetails.get("type") in {"keyword", "constant_keyword"}:
                exact_field = f"{path}.{subfield}"
                break

        searchable = field_type in FILTERABLE_TYPES
        supports_exact = field_type in EXACT_TYPES or exact_field != path
        aggregatable = field_type in EXACT_TYPES or exact_field != path
        fields.append({
            "name": path,
            "type": field_type,
            "searchable": searchable,
            "exact_field": exact_field,
            "supports_exact": supports_exact,
            "aggregatable": aggregatable,
            "sortable": aggregatable or field_type in {"text"} and exact_field != path,
            "nested_path": current_nested,
        })
    return fields


def get_index_fields(es: Any, index: str) -> list[dict[str, Any]]:
    """Load and flatten the mapping for one index."""
    mapping = es.indices.get_mapping(index=index)
    index_mapping = mapping.get(index)
    if index_mapping is None and len(mapping) == 1:
        index_mapping = next(iter(mapping.values()))
    if index_mapping is None:
        raise ValueError(f"Mapping not found for index: {index}")
    properties = index_mapping.get("mappings", {}).get("properties", {})
    fields = flatten_properties(properties)
    runtime_fields = index_mapping.get("mappings", {}).get("runtime", {})
    for name, details in runtime_fields.items():
        field_type = details.get("type", "")
        fields.append({
            "name": name,
            "type": field_type,
            "searchable": field_type in FILTERABLE_TYPES,
            "exact_field": name,
            "supports_exact": field_type in EXACT_TYPES,
            "aggregatable": field_type in EXACT_TYPES,
            "sortable": field_type in EXACT_TYPES,
            "nested_path": None,
            "runtime": True,
        })
    return fields


def source_value(source: dict[str, Any], dotted_path: str) -> Any:
    """Read a nested value from an Elasticsearch _source using dot notation."""
    value: Any = source
    for part in dotted_path.split("."):
        if not isinstance(value, dict) or part not in value:
            return None
        value = value[part]
    return value
